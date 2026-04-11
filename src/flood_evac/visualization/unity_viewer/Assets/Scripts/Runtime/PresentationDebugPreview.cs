using System.Collections.Generic;
using FloodEvac.Visualization.UnityViewer.Contracts;
using UnityEngine;

namespace FloodEvac.Visualization.UnityViewer.Runtime
{
    public sealed class PresentationDebugPreview : MonoBehaviour
    {
        private const float RoadHeightOffset = 0.05f;
        private const float NodeHeightOffset = 0.2f;
        private const float EventHeightOffset = 2.0f;

        private readonly Dictionary<int, Vector3> edgeAnchors = new();
        private GameObject previewRoot;
        private Material roadMaterial;
        private Material nodeMaterial;
        private Material eventMaterial;
        private Material groundMaterial;

        public void Build(
            SceneRoadBindingDto[] roadBindings,
            SceneNodeBindingDto[] nodeBindings,
            TimelineEventDto[] timelineEvents
        )
        {
            ClearExistingPreview();

            previewRoot = new GameObject("PresentationDebugPreview");
            previewRoot.transform.SetParent(transform, false);

            var bounds = BuildRoadPreview(previewRoot.transform, roadBindings);
            bounds = BuildNodePreview(previewRoot.transform, nodeBindings, bounds);
            BuildEventPreview(previewRoot.transform, timelineEvents);
            CreateGround(bounds);
            FrameMainCamera(bounds);
        }

        private void ClearExistingPreview()
        {
            edgeAnchors.Clear();

            if (previewRoot == null)
            {
                return;
            }

            if (Application.isPlaying)
            {
                Destroy(previewRoot);
            }
            else
            {
                DestroyImmediate(previewRoot);
            }

            previewRoot = null;
        }

        private Bounds BuildRoadPreview(Transform root, SceneRoadBindingDto[] roadBindings)
        {
            var roadsRoot = new GameObject("Roads");
            roadsRoot.transform.SetParent(root, false);

            if (roadMaterial == null)
            {
                roadMaterial = CreateMaterial(new Color(0.82f, 0.84f, 0.88f, 1.0f));
            }

            var initializedBounds = false;
            var bounds = new Bounds(Vector3.zero, Vector3.one);

            foreach (var road in roadBindings)
            {
                if (road.centerline == null || road.centerline.Length < 2)
                {
                    continue;
                }

                var positions = new Vector3[road.centerline.Length];
                var anchorSum = Vector3.zero;

                for (var index = 0; index < road.centerline.Length; index += 1)
                {
                    var point = road.centerline[index];
                    var position = new Vector3(point.x, point.y + RoadHeightOffset, point.z);
                    positions[index] = position;
                    anchorSum += position;

                    if (!initializedBounds)
                    {
                        bounds = new Bounds(position, Vector3.zero);
                        initializedBounds = true;
                    }
                    else
                    {
                        bounds.Encapsulate(position);
                    }
                }

                edgeAnchors[road.edge_id] = anchorSum / positions.Length;

                var lineObject = new GameObject($"Road_{road.edge_id}");
                lineObject.transform.SetParent(roadsRoot.transform, false);

                var renderer = lineObject.AddComponent<LineRenderer>();
                renderer.useWorldSpace = true;
                renderer.positionCount = positions.Length;
                renderer.SetPositions(positions);
                renderer.sharedMaterial = roadMaterial;
                renderer.startColor = roadMaterial.color;
                renderer.endColor = roadMaterial.color;
                renderer.numCapVertices = 4;
                renderer.numCornerVertices = 2;
                renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                renderer.receiveShadows = false;
                renderer.widthMultiplier = Mathf.Clamp(1.2f + (road.lane_count_visual * 0.55f), 1.25f, 3.2f);
            }

            return initializedBounds ? bounds : new Bounds(Vector3.zero, new Vector3(100.0f, 1.0f, 100.0f));
        }

        private Bounds BuildNodePreview(Transform root, SceneNodeBindingDto[] nodeBindings, Bounds bounds)
        {
            var nodesRoot = new GameObject("Nodes");
            nodesRoot.transform.SetParent(root, false);

            if (nodeMaterial == null)
            {
                nodeMaterial = CreateMaterial(new Color(0.24f, 0.31f, 0.39f, 1.0f));
            }

            foreach (var node in nodeBindings)
            {
                var nodeMarker = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                nodeMarker.name = $"Node_{node.node_id}";
                nodeMarker.transform.SetParent(nodesRoot.transform, false);
                nodeMarker.transform.position = new Vector3(
                    node.position.x,
                    node.position.y + NodeHeightOffset,
                    node.position.z
                );

                var radius = Mathf.Clamp(node.intersection_radius_m * 0.16f, 0.45f, 1.35f);
                nodeMarker.transform.localScale = Vector3.one * radius;

                var renderer = nodeMarker.GetComponent<Renderer>();
                if (renderer != null)
                {
                    renderer.sharedMaterial = nodeMaterial;
                    renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                    renderer.receiveShadows = false;
                }

                var collider = nodeMarker.GetComponent<Collider>();
                if (collider != null)
                {
                    DestroyCollider(collider);
                }

                bounds.Encapsulate(nodeMarker.transform.position);
            }

            return bounds;
        }

        private void BuildEventPreview(Transform root, TimelineEventDto[] timelineEvents)
        {
            var eventsRoot = new GameObject("Events");
            eventsRoot.transform.SetParent(root, false);

            if (eventMaterial == null)
            {
                eventMaterial = CreateMaterial(new Color(0.87f, 0.35f, 0.24f, 1.0f));
            }

            for (var index = 0; index < timelineEvents.Length; index += 1)
            {
                var timelineEvent = timelineEvents[index];
                if (!edgeAnchors.TryGetValue(timelineEvent.edge_id, out var anchor))
                {
                    continue;
                }

                var eventMarker = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                eventMarker.name = $"Event_{index}_{timelineEvent.event_type}";
                eventMarker.transform.SetParent(eventsRoot.transform, false);
                eventMarker.transform.position = anchor + new Vector3(0.0f, EventHeightOffset, 0.0f);
                eventMarker.transform.localScale = new Vector3(1.8f, 4.0f, 1.8f);

                var renderer = eventMarker.GetComponent<Renderer>();
                if (renderer != null)
                {
                    renderer.sharedMaterial = eventMaterial;
                    renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                    renderer.receiveShadows = false;
                }

                var collider = eventMarker.GetComponent<Collider>();
                if (collider != null)
                {
                    DestroyCollider(collider);
                }
            }
        }

        private void CreateGround(Bounds bounds)
        {
            if (previewRoot == null)
            {
                return;
            }

            if (groundMaterial == null)
            {
                groundMaterial = CreateMaterial(new Color(0.10f, 0.13f, 0.16f, 1.0f));
            }

            var ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
            ground.name = "Ground";
            ground.transform.SetParent(previewRoot.transform, false);
            ground.transform.position = new Vector3(bounds.center.x, -0.05f, bounds.center.z);

            var size = Mathf.Max(bounds.size.x, bounds.size.z) * 1.15f;
            ground.transform.localScale = new Vector3(size / 10.0f, 1.0f, size / 10.0f);

            var renderer = ground.GetComponent<Renderer>();
            if (renderer != null)
            {
                renderer.sharedMaterial = groundMaterial;
                renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                renderer.receiveShadows = false;
            }

            var collider = ground.GetComponent<Collider>();
            if (collider != null)
            {
                DestroyCollider(collider);
            }
        }

        private void FrameMainCamera(Bounds bounds)
        {
            var camera = Camera.main;
            if (camera == null)
            {
                camera = FindAnyObjectByType<Camera>();
            }

            if (camera == null)
            {
                return;
            }

            var orthographicSize = Mathf.Max(bounds.extents.x, bounds.extents.z) * 1.08f;
            var elevation = Mathf.Max(orthographicSize * 1.5f, 400.0f);

            camera.orthographic = true;
            camera.orthographicSize = orthographicSize;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0.90f, 0.93f, 0.96f, 1.0f);
            camera.nearClipPlane = 0.1f;
            camera.farClipPlane = Mathf.Max(elevation * 4.0f, 5000.0f);
            camera.transform.position = bounds.center + new Vector3(0.0f, elevation, 0.0f);
            camera.transform.rotation = Quaternion.Euler(90.0f, 0.0f, 0.0f);
        }

        private static void DestroyCollider(Collider collider)
        {
            if (Application.isPlaying)
            {
                Destroy(collider);
            }
            else
            {
                DestroyImmediate(collider);
            }
        }

        private static Material CreateMaterial(Color color)
        {
            var shader = Shader.Find("Universal Render Pipeline/Unlit");
            if (shader != null)
            {
                var material = new Material(shader);
                material.SetColor("_BaseColor", color);
                return material;
            }

            shader = Shader.Find("Unlit/Color");
            if (shader != null)
            {
                var material = new Material(shader);
                material.SetColor("_Color", color);
                return material;
            }

            shader = Shader.Find("Sprites/Default");
            if (shader != null)
            {
                var material = new Material(shader);
                material.color = color;
                return material;
            }

            shader = Shader.Find("Standard") ?? Shader.Find("Sprites/Default");
            var material = new Material(shader);
            material.color = color;
            return material;
        }
    }
}
