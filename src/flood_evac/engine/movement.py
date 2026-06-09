"""
The Movement Engine, This is where agents actually hit the road

It moves agents along their routes tick-by-tick while enforcing physically realistic 
constraints like transit delays, service rates (capacity), and spatial spillback 
(traffic jams backing up)
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from flood_evac.models.data import PacketStatus

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState
    from flood_evac.config.models import SimulationConfig


class MovementEngine:
    """
    Handles the physical simulation of agents driving on the network
    
    We track everyone's position by keeping a mapping of edge -> transit list 
    (agents currently driving down the edge) and queue list (agents waiting 
    at the end of the edge to enter the intersection)
    """

    # writer: Omar
    def __init__(self, network: "NetworkState", config: "SimulationConfig") -> None:
        self.network = network
        self.config = config
        
        # Dicts keyed by edge_tuple (u, v, key)
        self.transit_list: dict[tuple[int, int, int], list[tuple["Agent", float]]] = {}
        self.queue_list: dict[tuple[int, int, int], list["Agent"]] = {}
        self.flow_credits: dict[tuple[int, int, int], float] = {}
        self.exit_node_ids: set[int] = set()
        self._transit_total_ticks: dict[tuple[int, tuple[int, int, int]], float] = {}
        self._active_transit_edges: set[tuple[int, int, int]] = set()
        self._active_queue_edges: set[tuple[int, int, int]] = set()
        self._occupied_edges: set[tuple[int, int, int]] = set()
        # agents stranded on an edge that flooded closed during the last step
        # (edge_key -> list of agents). Reset each step. Read by metrics so a
        # stranded agent still gets its exposure tick before it leaves transit.
        self.last_stranded: dict[tuple[int, int, int], list["Agent"]] = {}

        # Initialize lists for all edges
        for edge_key in network._states.keys():
            self.transit_list[edge_key] = []
            self.queue_list[edge_key] = []
            self.flow_credits[edge_key] = 0.0

    # writer: Omar
    def _best_open_key(self, u: int, v: int) -> int | None:
        """Pick the best open parallel key for node pair (u, v)

        Routing returns only node IDs, so the parallel key is not carried. At
        move time pick the open edge (speed_multiplier > 0) with the lowest
        ff_time_sec. Returns None if no parallel edge between u and v is open.
        This keeps movement on the same edge routing would have used instead of
        always driving key 0 (which may be closed while key 1 is open).
        """
        graph = self.network._canonical.graph
        if not graph.has_edge(u, v):
            return None
        best_key = None
        best_ff = math.inf
        for key in graph[u][v]:
            edge_key = (u, v, key)
            state = self.network._states.get(edge_key)
            if state is None or state.speed_multiplier == 0.0:
                continue
            if edge_key not in self.transit_list:
                continue
            ff = graph[u][v][key].get("ff_time_sec", math.inf)
            if ff < best_ff:
                best_ff = ff
                best_key = key
        return best_key

    # writer: Omar
    def _edge_storage_capacity(self, edge_key: tuple[int, int, int]) -> float:
        """Max vehicles an edge can physically hold.

        Jam density ~133 veh/km/lane times lanes times length. storage_multiplier
        grows storage when contraflow adds lanes.
        """
        u, v, key = edge_key
        attrs = self.network._canonical.graph.get_edge_data(u, v, key)
        state = self.network.get_edge_state(u, v, key)
        lanes = attrs.get("lanes_est", 1.0) * state.storage_multiplier
        length = attrs.get("length_m", 1.0)
        return max(1.0, 133.0 * lanes * (length / 1000.0))

    # writer: Omar
    def _edge_occupancy(self, edge_key: tuple[int, int, int]) -> float:
        """Vehicles currently on the edge (driving + queued at its end)."""
        return sum(a.num_vehicles for a, _ in self.transit_list[edge_key]) + \
               sum(a.num_vehicles for a in self.queue_list[edge_key])

    # writer: Omar
    def has_storage_room(self, edge_key: tuple[int, int, int], num_vehicles: float) -> bool:
        """True if the edge can hold num_vehicles more without passing jam density."""
        return self._edge_occupancy(edge_key) + num_vehicles <= self._edge_storage_capacity(edge_key)

    # writer: Omar
    def try_admit_to_edge(self, agent: "Agent", edge_key: tuple[int, int, int]) -> bool:
        """Admit an agent onto an edge only if the edge has storage room.

        Used at origin injection so new agents queue at their origin node
        instead of piling onto a full first edge past jam density. Returns True
        if admitted (agent handed to add_agent_to_edge), False if the edge is
        full and the agent should wait at the origin and retry next tick.
        """
        if not self.has_storage_room(edge_key, agent.num_vehicles):
            return False
        self.add_agent_to_edge(agent, edge_key)
        return True

    # writer: Omar
    def add_agent_to_edge(self, agent: "Agent", edge_key: tuple[int, int, int]) -> None:
        """
        Drop an agent onto the beginning of an edge
        
        This flips their status to IN_TRANSIT and figures out how many ticks 
        it'll take them to drive the length of the edge based on speed limits 
        and any flood-related speed reductions
        """
        agent.status = PacketStatus.IN_TRANSIT
        
        # Look up edge static properties
        u, v, key = edge_key
        attrs = self.network._canonical.graph.get_edge_data(u, v, key)
        ff_time_sec = attrs.get("ff_time_sec", math.inf)
        
        # Look up edge dynamic properties
        state = self.network.get_edge_state(u, v, key)
        if state.speed_multiplier == 0.0 or not math.isfinite(ff_time_sec):
            agent.status = PacketStatus.TRAPPED
            return
        effective_transit_sec = ff_time_sec / state.speed_multiplier
        if not math.isfinite(effective_transit_sec):
            agent.status = PacketStatus.TRAPPED
            return
            
        # Calculate ticks
        transit_ticks = math.ceil(effective_transit_sec / self.config.tick_duration_sec)
        
        self.transit_list[edge_key].append((agent, float(transit_ticks)))
        self._transit_total_ticks[(agent.agent_id, edge_key)] = max(float(transit_ticks), 1.0)
        self._active_transit_edges.add(edge_key)
        self._occupied_edges.add(edge_key)

    # writer: Omar
    def _advance_transit(self) -> None:
       #Tick down the transit timer for everyone currently driving. Once they finish the drive, dump them into the edge's queue
        
        active_transit_edges = (
            list(self._active_transit_edges)
            if self._active_transit_edges
            else [edge for edge, agents in self.transit_list.items() if agents]
        )
        for edge_key in active_transit_edges:
            t_list = self.transit_list[edge_key]
            # If the edge flooded closed mid-drive, strand the cars on it.
            # A road that floods should trap the cars on it, not let them
            # coast to the end at the old speed.
            edge_state = self.network._states.get(edge_key)
            if edge_state is not None and edge_state.speed_multiplier == 0.0 and t_list:
                stranded = []
                for agent, _ in t_list:
                    agent.status = PacketStatus.TRAPPED
                    self._transit_total_ticks.pop((agent.agent_id, edge_key), None)
                    stranded.append(agent)
                self.last_stranded[edge_key] = stranded
                self.transit_list[edge_key] = []
                self._active_transit_edges.discard(edge_key)
                continue
            new_t_list: list[tuple["Agent", float]] = []
            for agent, remaining in t_list:
                remaining -= 1.0
                if remaining <= 0.0:
                    agent.status = PacketStatus.IN_QUEUE
                    self.queue_list[edge_key].append(agent)
                    self._active_queue_edges.add(edge_key)
                    self._occupied_edges.add(edge_key)
                    self._transit_total_ticks.pop((agent.agent_id, edge_key), None)

                else:
                    new_t_list.append((agent, remaining))
            self.transit_list[edge_key] = new_t_list
            if new_t_list:
                self._active_transit_edges.add(edge_key)
                self._occupied_edges.add(edge_key)
            else:
                self._active_transit_edges.discard(edge_key)

    # writer: Omar
    def _node_discharge_per_tick(self, v: int) -> float:
        """Max vehicles a junction node v can discharge in one tick.

        A junction is one conflict point shared by all its inbound approaches,
        so total throughput is bounded by the single highest-capacity approach,
        not the sum of all of them. Without this a 4-way node passes 4x flow
        through one point with no competition.
        """
        graph = self.network._canonical.graph
        if v not in graph:
            return 0.0
        best = 0.0
        for u in graph.predecessors(v):
            for key in graph[u][v]:
                attrs = graph[u][v][key]
                state = self.network.get_edge_state(u, v, key)
                cap = attrs.get("capacity_veh_per_hour", 0.0) * state.capacity_multiplier
                rate = cap * (self.config.tick_duration_sec / 3600.0)
                if rate > best:
                    best = rate
        return best

    # writer: Omar
    def _process_queues(self, tick: int = 0) -> None:
        """
        Process the intersection queues and let agents move to their next edge

        We accumulate "flow credits" based on the edge's capacity. When enough
        credits build up, we let vehicles through—as long as the next edge isn't
        already backed up with a traffic jam (spillback)

        A per-node discharge budget is shared across all inbound edges of a
        junction, so several approaches into the same node compete for one
        conflict point instead of each discharging on its own capacity.
        """

        active_queue_edges = (
            list(self._active_queue_edges)
            if self._active_queue_edges
            else [edge for edge, agents in self.queue_list.items() if agents]
        )
        # Per-junction discharge budget for this tick, shared by all inbound
        # edges of node v. Computed lazily. released_nodes tracks nodes that
        # already let a packet through this tick, so the first (possibly
        # indivisible) head packet always flows even when node_rate < head.
        node_budget: dict[int, float] = {}
        released_nodes: set[int] = set()
        for edge_key in active_queue_edges:
            q_list = self.queue_list[edge_key]
            if not q_list:
                self._active_queue_edges.discard(edge_key)
                continue

            # Calculate service rate per tick
            u, v, key = edge_key
            attrs = self.network._canonical.graph.get_edge_data(u, v, key)
            state = self.network.get_edge_state(u, v, key)
            
            capacity_veh_per_hr = attrs.get("capacity_veh_per_hour", 0.0)
            effective_capacity_veh_per_hr = capacity_veh_per_hr * state.capacity_multiplier
            service_rate_per_tick = effective_capacity_veh_per_hr * (self.config.tick_duration_sec / 3600.0)
            
            # Accumulate fractional flow credits
            self.flow_credits[edge_key] += service_rate_per_tick

            # Cap banked credits. Without this, an edge blocked by downstream
            # spillback keeps banking capacity every tick, then dumps a whole
            # jam in one tick when the block clears. An intersection cannot
            # store throughput, so limit credits to one tick of service or the
            # head packet (whichever is larger, so an indivisible packet can
            # still leave).
            credit_cap = max(service_rate_per_tick, float(q_list[0].num_vehicles))
            if self.flow_credits[edge_key] > credit_cap:
                self.flow_credits[edge_key] = credit_cap

            node_budget.setdefault(v, self._node_discharge_per_tick(v))

            # Release agents while queue has items and we have enough flow credits
            while q_list and self.flow_credits[edge_key] >= q_list[0].num_vehicles:
                agent = q_list[0]

                # Junction conflict point: cap total release across all inbound
                # edges of node v. The first packet of the tick always passes
                # (indivisible head), later ones need remaining node budget.
                if v in released_nodes and node_budget[v] < agent.num_vehicles:
                    break

                # Check downstream block (spillback)
                can_move = True

                current_node = v
                next_node = None
                route_desynced = current_node not in agent.route

                if current_node in agent.route:
                    current_idx = agent.route.index(current_node)
                    if current_idx + 1 < len(agent.route):
                        next_node = agent.route[current_idx + 1]
                        
                # Pick the open parallel edge for the next hop (not always key 0)
                target_key = None
                if next_node is not None:
                    best_key = self._best_open_key(current_node, next_node)
                    if best_key is not None:
                        target_key = (current_node, next_node, best_key)

                if target_key is not None:
                    if not self.has_storage_room(target_key, agent.num_vehicles):
                        can_move = False

                if can_move:
                    q_list.pop(0)
                    self.flow_credits[edge_key] -= agent.num_vehicles
                    node_budget[v] -= agent.num_vehicles
                    released_nodes.add(v)

                    # Move to next edge or evacuate
                    agent.current_node_id = current_node

                    if next_node is not None:
                        if target_key is not None:
                            self.add_agent_to_edge(agent, target_key)
                        else:
                            # Route points through a closed/missing next edge.
                            # The agent has reached the node, so let routing
                            # replan next tick; ground-truth trap detection
                            # decides whether this is physically trapped.
                            agent.route = []
                            agent.status = PacketStatus.AT_NODE
                            agent.last_reroute_reason = "next_edge_unavailable_replan"
                    elif self._is_exit_node(current_node):
                        agent.status = PacketStatus.EVACUATED
                        agent.arrival_tick = tick
                        agent.actual_exit_node_id = current_node
                    else:
                        # Route ended at a non-exit or no longer contains the
                        # node just reached. Do not mark false evacuation.
                        agent.route = []
                        agent.status = PacketStatus.AT_NODE
                        agent.last_reroute_reason = (
                            "route_desync_replan"
                            if route_desynced
                            else "route_ended_before_exit_replan"
                        )
                else:
                    # Blocked by spillback
                    break

            if q_list:
                self._occupied_edges.add(edge_key)
            else:
                self._active_queue_edges.discard(edge_key)

    # writer: Omar
    def _sync_network_state(self) -> None:
        #Push our internal transit and queue headcounts out to the shared NetworkState so other components can see the congestion
        occupied_edges = (
            list(self._occupied_edges)
            if self._occupied_edges
            else [
                edge for edge in self.network._states.keys()
                if self.transit_list[edge] or self.queue_list[edge]
            ]
        )
        for edge_key in occupied_edges:
            t_count = sum(a.num_vehicles for a, _ in self.transit_list[edge_key])
            q_count = sum(a.num_vehicles for a in self.queue_list[edge_key])
            self.network.set_occupancy(*edge_key, t_count + q_count)
            self.network.set_queue_count(*edge_key, q_count)
            if t_count + q_count == 0:
                self._occupied_edges.discard(edge_key)

    def _is_exit_node(self, node_id: int) -> bool:
        if self.exit_node_ids:
            return node_id in self.exit_node_ids
        graph = self.network._canonical.graph
        if node_id not in graph:
            return False
        return bool(graph.nodes[node_id].get("is_exit", False))

    # writer: Omar
    def step(self, tick: int = 0) -> None:
        #Push the movement simulation forward by a single tick
        self.last_stranded = {}
        self._advance_transit()
        self._process_queues(tick)
        self._sync_network_state()

    # writer: Omar
    def snapshot_agent_positions(self, agents) -> list[dict]:
        rows = []
        seen = set()

        for edge_key in list(self._active_transit_edges):
            transit_agents = self.transit_list[edge_key]
            u, v, key = edge_key
            for agent, remaining in transit_agents:
                total = self._transit_total_ticks.get((agent.agent_id, edge_key), remaining)
                progress = 1.0 - (max(remaining, 0.0) / max(total, 1.0))
                rows.append({
                    "agent_id": agent.agent_id,
                    "status": agent.status.name,
                    "node_id": None,
                    "edge": {"u": u, "v": v, "key": key},
                    "progress": progress,
                })
                seen.add(agent.agent_id)

        for edge_key in list(self._active_queue_edges):
            queued_agents = self.queue_list[edge_key]
            u, v, key = edge_key
            for agent in queued_agents:
                rows.append({
                    "agent_id": agent.agent_id,
                    "status": agent.status.name,
                    "node_id": v,
                    "edge": {"u": u, "v": v, "key": key},
                    "progress": 1.0,
                })
                seen.add(agent.agent_id)

        for agent in agents:
            if agent.agent_id in seen:
                continue
            rows.append({
                "agent_id": agent.agent_id,
                "status": agent.status.name,
                "node_id": agent.current_node_id or agent.origin_node_id,
                "edge": None,
                "progress": None,
            })

        return rows
