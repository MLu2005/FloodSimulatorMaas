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

    def __init__(self, network: "NetworkState", config: "SimulationConfig") -> None:
        self.network = network
        self.config = config
        
        # Dicts keyed by edge_tuple (u, v, key)
        self.transit_list: dict[tuple[int, int, int], list[tuple["Agent", float]]] = {}
        self.queue_list: dict[tuple[int, int, int], list["Agent"]] = {}
        self.flow_credits: dict[tuple[int, int, int], float] = {}
        self._transit_total_ticks: dict[tuple[int, tuple[int, int, int]], float] = {}
        self._active_transit_edges: set[tuple[int, int, int]] = set()
        self._active_queue_edges: set[tuple[int, int, int]] = set()
        self._occupied_edges: set[tuple[int, int, int]] = set()

        # Initialize lists for all edges
        for edge_key in network._states.keys():
            self.transit_list[edge_key] = []
            self.queue_list[edge_key] = []
            self.flow_credits[edge_key] = 0.0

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

    def _advance_transit(self) -> None:
       #Tick down the transit timer for everyone currently driving. Once they finish the drive, dump them into the edge's queue
        
        active_transit_edges = (
            list(self._active_transit_edges)
            if self._active_transit_edges
            else [edge for edge, agents in self.transit_list.items() if agents]
        )
        for edge_key in active_transit_edges:
            t_list = self.transit_list[edge_key]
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

    def _process_queues(self, tick: int = 0) -> None:
        """
        Process the intersection queues and let agents move to their next edge
        
        We accumulate "flow credits" based on the edge's capacity. When enough 
        credits build up, we let vehicles through—as long as the next edge isn't 
        already backed up with a traffic jam (spillback)
        """
        
        active_queue_edges = (
            list(self._active_queue_edges)
            if self._active_queue_edges
            else [edge for edge, agents in self.queue_list.items() if agents]
        )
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
            
            # Release agents while queue has items and we have enough flow credits
            while q_list and self.flow_credits[edge_key] >= q_list[0].num_vehicles:
                agent = q_list[0]
                
                # Check downstream block (spillback)
                can_move = True 
                
                current_node = v
                next_node = None
                
                if current_node in agent.route:
                    current_idx = agent.route.index(current_node)
                    if current_idx + 1 < len(agent.route):
                        next_node = agent.route[current_idx + 1]
                        
                if next_node is not None:
                    target_key = (current_node, next_node, 0)
                    if target_key in self.transit_list:
                        u_t, v_t, key_t = target_key
                        t_attrs = self.network._canonical.graph.get_edge_data(u_t, v_t, key_t)
                        lanes = t_attrs.get("lanes_est", 1.0)
                        length = t_attrs.get("length_m", 1.0)
                        # ~133 veh/km/lane jam density
                        storage_capacity = max(1.0, 133.0 * lanes * (length / 1000.0))
                        
                        target_occupancy = sum(a.num_vehicles for a, _ in self.transit_list[target_key]) + \
                                           sum(a.num_vehicles for a in self.queue_list[target_key])
                                           
                        if target_occupancy + agent.num_vehicles > storage_capacity:
                            can_move = False
                
                if can_move:
                    q_list.pop(0)
                    self.flow_credits[edge_key] -= agent.num_vehicles
                    
                    # Move to next edge or evacuate
                    agent.current_node_id = current_node
                    
                    if next_node is not None:
                        target_key = (current_node, next_node, 0)
                        if target_key in self.transit_list:
                            self.add_agent_to_edge(agent, target_key)
                        else:
                            agent.status = PacketStatus.EVACUATED
                            agent.arrival_tick = tick
                    else:
                        agent.status = PacketStatus.EVACUATED
                        agent.arrival_tick = tick
                else:
                    # Blocked by spillback
                    break

            if q_list:
                self._occupied_edges.add(edge_key)
            else:
                self._active_queue_edges.discard(edge_key)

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

    def step(self, tick: int = 0) -> None:
        #Push the movement simulation forward by a single tick
        self._advance_transit()
        self._process_queues(tick)
        self._sync_network_state()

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
