using System;

namespace FloodEvac.Visualization.UnityViewer.Contracts
{
    [Serializable]
    public sealed class ReplayManifestDto
    {
        public string protocol_version = "";
        public string scenario_id = "";
        public int seed = 0;
        public string routing_policy = "";
        public float tick_duration_sec = 0.0f;
        public int max_tick = 0;
        public string coordinate_system = "";
        public string edge_state_encoding = "";
        public string packet_state_encoding = "";
        public int node_count = 0;
        public int edge_count = 0;
        public int tick_count = 0;
        public int timeline_event_count = 0;
        public int edge_frame_count = 0;
        public int packet_frame_count = 0;
        public ReplayCapabilitiesDto capabilities = new();
        public ReplayArtifactsDto artifacts = new();
    }

    [Serializable]
    public sealed class ReplayCapabilitiesDto
    {
        public bool network_scene = true;
        public bool tick_metrics = true;
        public bool timeline_events = true;
        public bool edge_state_frames = false;
        public bool packet_state_frames = false;
        public bool live_stream_supported = false;
    }

    [Serializable]
    public sealed class ReplayArtifactsDto
    {
        public string run_summary = "run_summary.json";
        public string network_nodes = "network_nodes.json";
        public string network_edges = "network_edges.json";
        public string tick_metrics = "tick_metrics.json";
        public string timeline_events = "timeline_events.json";
        public string edge_state_frames = "edge_state_frames.json";
        public string packet_state_frames = "packet_state_frames.json";
    }

    [Serializable]
    public sealed class TimelineEventDto
    {
        public int tick = 0;
        public string source = "";
        public string event_type = "";
        public int edge_id = 0;
        public int from_node = 0;
        public int to_node = 0;
        public float factor = 0.0f;
        public string label = "";
    }

    [Serializable]
    public sealed class EdgeStateFrameDto
    {
        public int tick = 0;
        public int edge_id = 0;
        public int occupancy = 0;
        public int queue_count = 0;
        public float speed_multiplier = 1.0f;
        public float capacity_multiplier = 1.0f;
        public bool is_closed = false;
    }

    [Serializable]
    public sealed class PacketStateFrameDto
    {
        public int tick = 0;
        public int agent_id = 0;
        public string status = "";
        public int num_vehicles = 1;
        public int current_node_id = 0;
        public int edge_id = 0;
        public float remaining_ticks = 0.0f;
    }
}
