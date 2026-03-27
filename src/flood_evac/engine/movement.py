"""Movement Engine matching agents to physical edge capacity.

Advances agents along their computed routes tick-by-tick.
Enforces transit delays, service rate constraints, and spatial spillback.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState
    from flood_evac.config.models import SimulationConfig


class MovementEngine:
    """Simulates physical movement of agents across the road network.
    
    Tracks agent positions using transit lists and queue lists per edge.
    """

    def __init__(self, network: "NetworkState", config: "SimulationConfig") -> None:
        self.network = network
        self.config = config
        
        # Dicts keyed by edge_tuple (u, v, key)
        self.transit_list: dict[tuple[int, int, int], list[tuple["Agent", float]]] = {}
        self.queue_list: dict[tuple[int, int, int], list["Agent"]] = {}
        self.flow_credits: dict[tuple[int, int, int], float] = {}
        
        # Initialize lists for all edges
        for edge_key in network._states.keys():
            self.transit_list[edge_key] = []
            self.queue_list[edge_key] = []
            self.flow_credits[edge_key] = 0.0

    def add_agent_to_edge(self, agent: "Agent", edge_key: tuple[int, int, int]) -> None:
        """Inject an agent into the start of an edge's transit list.
        
        Status changes to IN_TRANSIT. Transit ticks are calculated from edge physics.
        """
        from flood_evac.models.data import PacketStatus

        agent.status = PacketStatus.IN_TRANSIT
        
        # Look up edge static properties
        u, v, key = edge_key
        attrs = self.network._canonical.graph.get_edge_data(u, v, key)
        ff_time_sec = attrs.get("ff_time_sec", math.inf)
        
        # Look up edge dynamic properties
        state = self.network.get_edge_state(u, v, key)
        if state.speed_multiplier == 0.0:
            effective_transit_sec = math.inf
        else:
            effective_transit_sec = ff_time_sec / state.speed_multiplier
            
        # Calculate ticks
        transit_ticks = math.ceil(effective_transit_sec / self.config.tick_duration_sec)
        
        self.transit_list[edge_key].append((agent, float(transit_ticks)))
        
    def _advance_transit(self) -> None:
        """Move agents through transit delay. Move to queue if transit is complete."""
        from flood_evac.models.data import PacketStatus
        
        for edge_key, t_list in self.transit_list.items():
            new_t_list: list[tuple["Agent", float]] = []
            for agent, remaining in t_list:
                remaining -= 1.0
                if remaining <= 0.0:
                    agent.status = PacketStatus.IN_QUEUE
                    self.queue_list[edge_key].append(agent)
                else:
                    new_t_list.append((agent, remaining))
            self.transit_list[edge_key] = new_t_list

    def _process_queues(self) -> None:
        """Release queued agents based on dynamic service rate (flow accumulation)."""
        from flood_evac.models.data import PacketStatus
        
        for edge_key, q_list in list(self.queue_list.items()):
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
                    else:
                        agent.status = PacketStatus.EVACUATED
                else:
                    # Blocked by spillback
                    break

    def _sync_network_state(self) -> None:
        """Update NetworkState to match internal movement engine lists."""
        for edge_key in self.network._states.keys():
            t_count = sum(a.num_vehicles for a, _ in self.transit_list[edge_key])
            q_count = sum(a.num_vehicles for a in self.queue_list[edge_key])
            self.network.set_occupancy(*edge_key, t_count + q_count)
            self.network.set_queue_count(*edge_key, q_count)

    def step(self) -> None:
        """Advance the simulation by one tick."""
        self._advance_transit()
        self._process_queues()
        self._sync_network_state()
