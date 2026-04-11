# Native 3D Visualization Research

## Purpose

This note summarizes how similar simulation systems handle visualization when the goal is not only reporting, but also:

- heavy 3D rendering
- dense live animation
- replay / time scrubbing
- future live streaming
- product growth over time

The real question is not whether browser visualization is possible.
It is.

The real question is whether browser-first is the smartest foundation for a project that may grow toward:

- dense animated traffic
- city-scale 3D scenes
- terrain, buildings, and hazards
- VR / immersive modes
- live simulator-to-renderer streaming

## Short Conclusion

The strongest pattern in current practice is:

- keep the simulator headless
- define a stable visualization protocol
- separate analytics views from heavy 3D rendering
- use a dedicated 3D runtime when realism, density, and interactivity become central

For this project, that currently points more toward:

- native 3D renderer as the main future client

than:

- browser-first as the primary renderer

However, recent web research is improving fast enough that the foundation should stay renderer-agnostic.
The wrong move would be hardwiring the simulator directly to either a browser stack or a game engine too early.

## What Similar Systems Actually Do

### 1. Eclipse MOSAIC

MOSAIC is one of the clearest direct precedents.

Its official docs explicitly split visualization into:

- a browser 2D visualizer for a "simple and instant impression"
- a dedicated 3D visualizer for vehicle movements and events

Observed pattern:

- browser view for lightweight monitoring
- dedicated 3D runtime for richer simulation playback

Why this matters:

- this is very close to the likely long-term shape of this project
- mature mobility tooling often separates quick web visibility from serious 3D view

### 2. SUMO

SUMO is a useful cautionary example.

Its GUI supports a 3D view through OpenSceneGraph, but the official docs still mark the 3D visualization as experimental and list:

- no pedestrian and cyclist models
- performance problems when simulating several vehicles
- stale scene reload behavior

Why this matters:

- it shows the limits of bolting heavier 3D onto a simulation GUI not designed around it
- the issue is not that 3D is impossible
- the issue is that ad hoc 3D tends to stall before becoming product-grade

### 3. CARLA

CARLA is the strongest example of what teams choose when realistic 3D is central, not optional.

Observed pattern:

- Unreal-based simulation runtime
- modular API
- scalable client-server architecture
- strong emphasis on sensors, assets, dynamic actors, and GPU-backed realism

Why this matters:

- when realism and dynamic scene fidelity matter, teams often pick a game-engine runtime, not a browser-first architecture
- CARLA also shows that decoupled control APIs matter as much as rendering quality

### 4. AnyLogic

AnyLogic is important because it signals where the broader simulation market is going.

Observed pattern:

- built-in 3D animation
- recent push toward NVIDIA Omniverse integration

Why this matters:

- even established simulation tools are pushing toward richer external 3D runtimes
- AnyLogic explicitly says expectations for realism and interactivity are growing
- it also says traditional 3D in simulation tools has often been limited

That is essentially the same pressure this project will face as it grows.

### 5. A/B Street

A/B Street is useful because it comes from an open-source, map-heavy transport context.

Observed pattern:

- strong domain-specific simulation stack
- docs explicitly discuss multiple UIs, including 3D / VR
- docs explicitly mention importing city slices into a game engine like Godot

Why this matters:

- it supports a platform mindset: reusable map/simulation data plus multiple frontends
- that is the right foundation for a growing project

## Researcher And Practitioner Opinions

### Frontiers 2023: Unity + SUMO + digital twin visualization

This paper is directly relevant.

It combines:

- SUMO for traffic simulation
- Unity for visualization
- middleware between them

Why it matters:

- researchers are already coupling traffic engines to game engines for 3D and VR-ready visualization

The paper is also valuable because it is not blindly optimistic.

It notes:

- many operational digital twins are impracticable for smaller users because of infrastructure, hardware, and data complexity
- the presented system is a proof of concept
- future iterations need stronger usability and user-requirement work

Interpretation:

- game-engine visualization is viable
- but complexity control and user-focused design are still major risks

### Applied Sciences 2025: SUMO + Unity VR co-simulation

This paper is especially useful because it names the hard integration problems explicitly.

The authors identify three major challenges:

- exact 3D coordinate alignment between SUMO and Unity
- synchronization between fixed-step simulation time and wall-clock rendering time
- defining performance measures for the whole integration

Why this matters:

- these are exactly the hidden problems that make many nice demo ideas expensive in real life
- they confirm that the foundation must include time-sync and geometry contracts, not just pretty rendering

The same paper also reports that, with the right step lengths and control, they achieved stable real-time behavior and frame rates above 90 FPS for VR.

Interpretation:

- dense 3D / VR is feasible
- but only with disciplined synchronization design

### ISPRS IJGI 2023: geospatial data in game engines

This paper gives a balanced researcher view of browser platforms versus game engines for urban digital twins.

Its core position is:

- browser platforms are accessible and strong in geospatial support
- game engines offer stronger immersion and real-time visual quality
- game engines still face real limitations around georeferencing and some real-time data handling

The paper explicitly says:

- browser-based platforms have strengths in accessibility and geospatial support, but their visualization capabilities and customization can be limited
- game engines have higher system requirements and require installation, but offer more functionality for immersive experiences
- modern game engines are promising for digital twins, but some limitations still need to be overcome before large-scale use becomes fully feasible

Interpretation:

- native 3D is not a free win
- geospatial correctness and streaming are still real engineering work

### Entertainment Computing 2026: game engines for open science software

This is not traffic-specific, but it captures researcher and practitioner attitudes well.

Reported positives:

- strong potential for visualization
- strong potential for simulation
- strong potential for education and communication

Reported barriers:

- skills gaps
- licensing concerns
- cost
- technical complexity

Interpretation:

- the main risk is not only FPS
- the main risk is building a technically powerful visualization stack the team cannot maintain

This argues for:

- a small protocol layer
- milestone-based growth
- careful renderer choice

not for:

- embedding everything directly into one engine with no abstraction

## Browser-Side Evidence

Browser rendering is not bad.
It is just constrained, especially for the target you described.

### deck.gl

deck.gl is one of the best browser-side options for large geospatial visualization.

Its official performance guide states:

- many basic layers stay fluid up to about 1 million items on older MacBook Pros
- frame rates can fall to low double digits near 10 million items
- browser contiguous memory limits still matter
- Chrome can cap individual allocations at 1 GB
- some layers may crash during GPU buffer generation somewhere between 10 million and 100 million items
- frequent data changes can cause visible stutter because layer updates regenerate buffers

Interpretation:

- web is excellent for analytics, overlays, dashboards, and moderate playback
- dense live animation with large changing state is where browser memory and update behavior become architectural concerns

### WebGPU

WebGPU is the main reason not to dismiss the web completely.

But MDN still marks it as:

- limited availability
- not Baseline across widely used browsers

Interpretation:

- WebGPU is promising
- but using it as the main product foundation still carries compatibility risk across machines and teammates

### Important Counterpoint: web is improving fast

A 2026 paper in *Environmental Modelling & Software* presents an interoperable web pipeline using:

- 3D Tiles 1.1
- a WebGPU viewer
- scalable streaming for urban digital twin datasets

The paper reports:

- high-performance web visualization of large-scale 3D city models
- interoperability through standards
- up to 7x better rendering performance on modern hardware

Interpretation:

- browser-first should not be dismissed as technically dead
- if the project later standardizes on 3D Tiles and WebGPU matures further, the web path could become much stronger
- this is another reason to keep the simulator protocol renderer-agnostic

## Native Runtime Evidence

### Godot

Godot's official docs are very relevant for the kind of renderer this project may need.

They state:

- `MultiMesh` provides high-performance drawing of a mesh multiple times using GPU instancing
- drawing thousands of `MeshInstance3D` nodes individually is slow
- `MultiMesh` can draw thousands of instances with a single draw call

That is directly aligned with a traffic-style workload where many vehicles share a small set of meshes.

Godot's documented drawback also matters:

- if instances are far apart, performance can degrade because the group is spatially indexed as one object

Interpretation:

- Godot gives the right primitive for dense repeated actors
- but scene partitioning still matters

### Unity

Unity's official docs say the same at a product level:

- GPU instancing reduces draw calls
- this significantly improves rendering performance
- GPU-driven techniques such as `DrawMeshInstancedIndirect` exist for more advanced cases

Interpretation:

- Unity is also a valid technical option for dense traffic-like visualization
- the real choice between Unity and Godot is more about team fit, licensing, toolchain, and integration strategy than raw conceptual capability

## Practical Interpretation For This Project

### What browser-first is good at

- charts
- metrics
- route and edge overlays
- scenario comparison
- lightweight replay
- easy sharing
- low-friction access

### What browser-first is weak at

- large continuously animated 3D scenes
- predictable memory behavior under very large dynamic datasets
- deep control over rendering pipeline and resource lifetime
- near-term VR ambitions

### What native 3D is good at

- GPU instancing
- large animated scenes
- terrain, buildings, roads, and vehicles in one runtime
- tighter control over asset streaming and memory
- future immersive / VR output

### What native 3D is weak at

- higher technical overhead
- more asset-pipeline and tooling complexity
- team skill risk
- higher chance of overbuilding too early

## The Real Constraint In This Repo Right Now

The current simulator is not yet producing render-grade live state.

Right now it mostly provides:

- grouped agents / packets
- queue lists
- transit lists with remaining ticks
- aggregate snapshots

That means the immediate foundation work should not be "build a flashy renderer".
It should be:

- define a visualization protocol
- export replay-ready state
- keep the renderer decoupled from simulation internals
- design timing and geometry contracts early

## Recommendation

For a growing project with possible heavy 3D ambitions:

1. Do not commit to browser-first as the primary renderer.
2. Do not tightly couple Python simulation logic to a game engine either.
3. Build a renderer-agnostic visualization protocol first.
4. Treat native 3D as the leading candidate for the main future renderer.
5. Keep the option for a web analytics or lightweight replay client later.
6. Benchmark before locking engine choice.

## Recommended Foundation

### Core architecture

- Python simulator
- versioned visualization export / stream schema
- replay bundle writer
- live stream interface for future real-time mode
- native 3D client
- optional web analytics client later

### First technical milestone

- export static map / network scene
- export per-tick edge state
- export event timeline
- export packet / agent state in a minimal form
- define interpolation rules between simulation ticks and render frames

### First renderer spike

Compare:

- Godot 4
- one small web proof of concept only as a baseline

Benchmark:

- road network
- terrain / buildings placeholder
- 10k, 50k, 100k animated visual instances
- timeline scrub
- live streaming mock
- memory profile
- time-sync behavior

## Current Leaning

If the team wants:

- serious 3D
- dense live animation
- room to grow into something product-like
- possible VR later

then the current evidence supports:

- native 3D renderer first
- browser dashboard second
- protocol-first architecture regardless

## Sources

- Eclipse MOSAIC 2D visualizer docs: https://eclipse.dev/mosaic/docs/visualization
- Eclipse MOSAIC 3D visualizer docs: https://eclipse.dev/mosaic/docs/visualization/3d-vis/
- SUMO GUI docs: https://sumo.dlr.de/docs/sumo-gui.html
- CARLA docs: https://carla.readthedocs.io/en/latest/
- CARLA introduction: https://carla.readthedocs.io/en/0.9.12/start_introduction/
- AnyLogic Omniverse integration blog: https://www.anylogic.com/blog/anylogic-advances-3d-animation-in-simulation-modeling-with-nvidia-omniverse/
- A/B Street map platform note: https://a-b-street.github.io/docs/tech/map/platform.html
- Frontiers paper on Unity + SUMO + digital twin visualization: https://www.frontiersin.org/journals/virtual-reality/articles/10.3389/frvir.2023.1048753/full
- Open-source VR traffic co-simulation paper: https://www.mdpi.com/2076-3417/15/17/9351
- Open geospatial data in game engines paper: https://www.mdpi.com/2220-9964/12/8/310
- Game engines for sustainable open science software: https://www.sciencedirect.com/science/article/pii/S1875952126000455
- Web urban digital twin visualization paper: https://www.sciencedirect.com/science/article/pii/S1364815226000101
- deck.gl performance guide: https://deck.gl/docs/developer-guide/performance
- MDN WebGPU API: https://developer.mozilla.org/en-US/docs/Web/API/WebGPU_API
- Godot `MultiMesh` docs: https://docs.godotengine.org/en/4.1/classes/class_multimesh.html
- Unity GPU instancing docs: https://docs.unity.cn/2021.1/Documentation/Manual/GPUInstancing.html
