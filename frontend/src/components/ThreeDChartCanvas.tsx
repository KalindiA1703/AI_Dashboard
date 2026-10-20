import { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { ThreeDModelData, ThreeDNode, DashboardTheme } from "../types";

interface ThreeDChartCanvasProps {
  modelData: ThreeDModelData;
  theme: DashboardTheme;
  chartTitle?: string;
}

interface ProjectedLabel {
  id: string;
  x: number;
  y: number;
  node: ThreeDNode;
  visible: boolean;
}

export function ThreeDChartCanvas({
  modelData,
  theme,
  chartTitle = "Perspective Mode",
}: ThreeDChartCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const animationFrameRef = useRef<number | null>(null);
  const meshesRef = useRef<Array<{ mesh: THREE.Mesh; node: ThreeDNode }>>([]);
  const anchorsRef = useRef<Array<{ node: ThreeDNode; anchor: THREE.Vector3 }>>([]);

  // Interactive States
  const [hoveredNode, setHoveredNode] = useState<ThreeDNode | null>(null);
  const [tooltipPos, setTooltipPos] = useState<{ x: number; y: number } | null>(null);
  const [showLabels, setShowLabels] = useState<boolean>(true);
  const [showLegend, setShowLegend] = useState<boolean>(true);
  const [isAutoRotate, setIsAutoRotate] = useState<boolean>(false);
  const [projectedLabels, setProjectedLabels] = useState<ProjectedLabel[]>([]);

  // Initial camera settings
  const isPie = modelData.model_type === "cylinder_pie" || !!modelData.nodes[0]?.start_angle;
  const camX = modelData.camera_position?.x ?? (isPie ? 0 : 15);
  const camY = modelData.camera_position?.y ?? (isPie ? 11 : 15);
  const camZ = modelData.camera_position?.z ?? (isPie ? 13 : 20);

  const lookX = modelData.look_at?.x ?? 0;
  const lookY = modelData.look_at?.y ?? (isPie ? 1.2 : 2.5);
  const lookZ = modelData.look_at?.z ?? 0;

  // Camera Presets
  const handleResetCamera = useCallback(() => {
    if (!cameraRef.current || !controlsRef.current) return;
    cameraRef.current.position.set(camX, camY, camZ);
    controlsRef.current.target.set(lookX, lookY, lookZ);
    controlsRef.current.update();
  }, [camX, camY, camZ, lookX, lookY, lookZ]);

  const handleTopDownCamera = useCallback(() => {
    if (!cameraRef.current || !controlsRef.current) return;
    cameraRef.current.position.set(0, isPie ? 20 : 25, 0.01);
    controlsRef.current.target.set(0, 0, 0);
    controlsRef.current.update();
  }, [isPie]);

  const handleSideAngleCamera = useCallback(() => {
    if (!cameraRef.current || !controlsRef.current) return;
    cameraRef.current.position.set(isPie ? 16 : 22, 6, isPie ? 16 : 22);
    controlsRef.current.target.set(lookX, lookY, lookZ);
    controlsRef.current.update();
  }, [isPie, lookX, lookY, lookZ]);

  // Highlight specific mesh by node ID (shared between raycast and legend hover)
  const setMeshHighlight = useCallback((targetNode: ThreeDNode | null) => {
    meshesRef.current.forEach(({ mesh, node }) => {
      const mat = mesh.material as THREE.MeshStandardMaterial;
      if (targetNode && node.id === targetNode.id) {
        mat.emissive.setHex(0x555555);
      } else {
        mat.emissive.setHex(0x000000);
      }
    });
  }, []);

  // Compute 2D Screen-space coordinates for all 3D data labels
  const updateLabelPositions = useCallback(() => {
    if (!containerRef.current || !cameraRef.current) return;
    const width = containerRef.current.clientWidth;
    const height = containerRef.current.clientHeight;
    if (!width || !height) return;

    const camera = cameraRef.current;
    const calculated: ProjectedLabel[] = [];

    anchorsRef.current.forEach(({ node, anchor }) => {
      const v = anchor.clone();
      v.project(camera);

      // v.z < 1.0 means the point is in front of the camera plane
      const inFront = v.z < 1.0;
      const sx = (v.x * 0.5 + 0.5) * width;
      const sy = (-(v.y * 0.5) + 0.5) * height;

      // Ensure label stays reasonably inside container boundaries
      const inBounds = sx >= 30 && sx <= width - 30 && sy >= 20 && sy <= height - 20;

      calculated.push({
        id: node.id,
        x: sx,
        y: sy,
        node,
        visible: inFront && inBounds,
      });
    });

    setProjectedLabels(calculated);
  }, []);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const width = container.clientWidth || 800;
    const height = container.clientHeight || 460;

    // 1. Scene
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(theme.palette.cardBg === "#ffffff" ? 0xf8fafc : 0x090e1a);

    // 2. Camera
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 1000);
    camera.position.set(camX, camY, camZ);
    cameraRef.current = camera;

    // 3. Renderer
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    // 4. Orbit Controls
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.05;
    controls.maxPolarAngle = Math.PI / 2 - 0.04; // Don't clip below base plane
    controls.minDistance = 4;
    controls.maxDistance = 120;
    controls.target.set(lookX, lookY, lookZ);
    controls.autoRotate = isAutoRotate;
    controls.autoRotateSpeed = 1.6;
    controlsRef.current = controls;

    // 5. Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.75);
    scene.add(ambientLight);

    const hemiLight = new THREE.HemisphereLight(0xffffff, 0x1e293b, 0.65);
    hemiLight.position.set(0, 50, 0);
    scene.add(hemiLight);

    const dirLight = new THREE.DirectionalLight(0xffffff, 0.9);
    dirLight.position.set(25, 40, 20);
    dirLight.castShadow = true;
    dirLight.shadow.mapSize.width = 1024;
    dirLight.shadow.mapSize.height = 1024;
    scene.add(dirLight);

    // Subtle rim light for 3D depth pop
    const rimLight = new THREE.DirectionalLight(0x6366f1, 0.4);
    rimLight.position.set(-20, 15, -20);
    scene.add(rimLight);

    // 6. Ground Grid & Soft Radial Platform
    const gridDim = Math.max(modelData.grid?.width || 20, modelData.grid?.depth || 20);
    const gridHelper = new THREE.GridHelper(
      gridDim * 1.35,
      Math.max(10, Math.floor(gridDim / 1.5)),
      0x475569,
      0x1e293b
    );
    gridHelper.position.y = -0.01;
    scene.add(gridHelper);

    // 7. Meshes & 3D Anchor Points
    const meshes: Array<{ mesh: THREE.Mesh; node: ThreeDNode }> = [];
    const anchors: Array<{ node: ThreeDNode; anchor: THREE.Vector3 }> = [];

    modelData.nodes.forEach((node) => {
      let geometry: THREE.BufferGeometry;
      let anchorVector: THREE.Vector3;

      if (node.radius !== undefined && node.start_angle !== undefined && node.end_angle !== undefined) {
        // Cylindrical Sector (Donut / Pie 3D)
        const thetaLength = Math.max(0.01, node.end_angle - node.start_angle);
        const pieHeight = node.height || 2.4;
        geometry = new THREE.CylinderGeometry(
          node.radius,
          node.radius,
          pieHeight,
          36,
          1,
          false,
          node.start_angle,
          thetaLength
        );

        // Mid-point radial anchor for data label callout
        const midAngle = (node.start_angle + node.end_angle) / 2;
        const radialDist = node.radius * 0.65;
        anchorVector = new THREE.Vector3(
          Math.cos(midAngle) * radialDist,
          pieHeight + 0.35,
          Math.sin(midAngle) * radialDist
        );
      } else {
        // Rectangular Extruded Prism Bar
        const w = node.dimensions?.width || 1.3;
        const h = Math.max(0.3, node.dimensions?.height || 1.0);
        const d = node.dimensions?.depth || 1.3;
        geometry = new THREE.BoxGeometry(w, h, d);

        const posX = node.position?.x || 0;
        const posY = node.position?.y || h / 2;
        const posZ = node.position?.z || 0;
        anchorVector = new THREE.Vector3(posX, posY + h / 2 + 0.45, posZ);
      }

      const material = new THREE.MeshStandardMaterial({
        color: new THREE.Color(node.color || "#6366f1"),
        roughness: 0.32,
        metalness: 0.18,
      });

      const mesh = new THREE.Mesh(geometry, material);
      mesh.castShadow = true;
      mesh.receiveShadow = true;

      if (node.position) {
        mesh.position.set(node.position.x, node.position.y, node.position.z);
      } else {
        mesh.position.set(0, (node.height || 2.4) / 2, 0);
      }

      scene.add(mesh);
      meshes.push({ mesh, node });
      anchors.push({ node, anchor: anchorVector });
    });

    meshesRef.current = meshes;
    anchorsRef.current = anchors;

    // 8. Raycasting on Mouse Move
    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();

    const onMouseMove = (event: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;

      raycaster.setFromCamera(mouse, camera);
      const intersects = raycaster.intersectObjects(meshes.map((m) => m.mesh));

      if (intersects.length > 0) {
        const hit = intersects[0];
        const match = meshes.find((m) => m.mesh === hit.object);
        if (match) {
          setHoveredNode(match.node);
          setTooltipPos({ x: event.clientX - rect.left, y: event.clientY - rect.top });
          renderer.domElement.style.cursor = "pointer";
          setMeshHighlight(match.node);
          return;
        }
      }

      // No hit
      setHoveredNode(null);
      setTooltipPos(null);
      renderer.domElement.style.cursor = "default";
      setMeshHighlight(null);
    };

    const canvasElem = renderer.domElement;
    canvasElem.addEventListener("mousemove", onMouseMove);

    // 9. Update labels on OrbitControls change
    controls.addEventListener("change", updateLabelPositions);

    // Initial label positioning
    setTimeout(updateLabelPositions, 50);

    // 10. Resize Observer
    const resizeObserver = new ResizeObserver(() => {
      if (!container || !renderer || !camera) return;
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 460;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      updateLabelPositions();
    });
    resizeObserver.observe(container);

    // 11. Animation Loop
    const animate = () => {
      controls.update();
      if (controls.autoRotate) {
        updateLabelPositions();
      }
      renderer.render(scene, camera);
      animationFrameRef.current = requestAnimationFrame(animate);
    };
    animate();

    // 12. Cleanup
    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
      }
      canvasElem.removeEventListener("mousemove", onMouseMove);
      controls.removeEventListener("change", updateLabelPositions);
      resizeObserver.disconnect();

      meshes.forEach(({ mesh }) => {
        mesh.geometry.dispose();
        if (Array.isArray(mesh.material)) {
          mesh.material.forEach((mat) => mat.dispose());
        } else {
          mesh.material.dispose();
        }
        scene.remove(mesh);
      });

      controls.dispose();
      renderer.dispose();
      if (renderer.domElement && renderer.domElement.parentNode) {
        renderer.domElement.parentNode.removeChild(renderer.domElement);
      }
    };
  }, [modelData, theme, camX, camY, camZ, lookX, lookY, lookZ, isAutoRotate, updateLabelPositions, setMeshHighlight]);

  // Sync autoRotate state with OrbitControls instance
  useEffect(() => {
    if (controlsRef.current) {
      controlsRef.current.autoRotate = isAutoRotate;
    }
  }, [isAutoRotate]);

  // Legend Hover Handlers
  const handleLegendHover = (node: ThreeDNode) => {
    setHoveredNode(node);
    setMeshHighlight(node);
  };

  const handleLegendLeave = () => {
    setHoveredNode(null);
    setMeshHighlight(null);
  };

  return (
    <div
      style={{
        position: "relative",
        width: "100%",
        height: "460px",
        borderRadius: "var(--radius-lg, 14px)",
        overflow: "hidden",
        border: `1px solid ${theme.palette.border}`,
        background: theme.palette.cardBg === "#ffffff" ? "#f8fafc" : "#090e1a",
        boxShadow: "inset 0 0 40px rgba(0,0,0,0.5)",
      }}
    >
      {/* 3D WebGL Canvas Container */}
      <div
        ref={containerRef}
        style={{
          width: "100%",
          height: "100%",
        }}
      />

      {/* Top Left: Controls & Toggles Toolbar */}
      <div
        style={{
          position: "absolute",
          top: "14px",
          left: "14px",
          display: "flex",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "8px",
          zIndex: 10,
        }}
      >
        <span
          style={{
            fontSize: "0.74rem",
            fontWeight: 700,
            padding: "5px 12px",
            background: "rgba(15, 23, 42, 0.85)",
            color: "#f8fafc",
            borderRadius: "8px",
            backdropFilter: "blur(8px)",
            border: "1px solid rgba(255, 255, 255, 0.12)",
            boxShadow: "0 4px 12px rgba(0,0,0,0.3)",
          }}
        >
          🧊 3D: {chartTitle}
        </span>

        {/* Data Labels Toggle */}
        <button
          type="button"
          onClick={() => setShowLabels(!showLabels)}
          style={{
            padding: "5px 11px",
            fontSize: "0.74rem",
            fontWeight: 600,
            background: showLabels ? "rgba(99, 102, 241, 0.3)" : "rgba(15, 23, 42, 0.8)",
            color: showLabels ? "#c7d2fe" : "#94a3b8",
            border: `1px solid ${showLabels ? "rgba(99, 102, 241, 0.55)" : "rgba(255, 255, 255, 0.1)"}`,
            borderRadius: "7px",
            cursor: "pointer",
            backdropFilter: "blur(6px)",
            display: "flex",
            alignItems: "center",
            gap: "5px",
            transition: "all 0.15s ease",
          }}
          title="Toggle visible 3D floating data labels directly on slices/bars"
        >
          <span>🏷️</span>
          <span>Labels: {showLabels ? "ON" : "OFF"}</span>
        </button>

        {/* Legend Toggle */}
        <button
          type="button"
          onClick={() => setShowLegend(!showLegend)}
          style={{
            padding: "5px 11px",
            fontSize: "0.74rem",
            fontWeight: 600,
            background: showLegend ? "rgba(56, 189, 248, 0.25)" : "rgba(15, 23, 42, 0.8)",
            color: showLegend ? "#bae6fd" : "#94a3b8",
            border: `1px solid ${showLegend ? "rgba(56, 189, 248, 0.5)" : "rgba(255, 255, 255, 0.1)"}`,
            borderRadius: "7px",
            cursor: "pointer",
            backdropFilter: "blur(6px)",
            display: "flex",
            alignItems: "center",
            gap: "5px",
            transition: "all 0.15s ease",
          }}
          title="Toggle interactive color legend overlay"
        >
          <span>📊</span>
          <span>Legend: {showLegend ? "ON" : "OFF"}</span>
        </button>

        {/* Turntable Auto-Rotate Toggle */}
        <button
          type="button"
          onClick={() => setIsAutoRotate(!isAutoRotate)}
          style={{
            padding: "5px 11px",
            fontSize: "0.74rem",
            fontWeight: 600,
            background: isAutoRotate ? "rgba(16, 185, 129, 0.25)" : "rgba(15, 23, 42, 0.8)",
            color: isAutoRotate ? "#a7f3d0" : "#94a3b8",
            border: `1px solid ${isAutoRotate ? "rgba(16, 185, 129, 0.5)" : "rgba(255, 255, 255, 0.1)"}`,
            borderRadius: "7px",
            cursor: "pointer",
            backdropFilter: "blur(6px)",
            display: "flex",
            alignItems: "center",
            gap: "5px",
            transition: "all 0.15s ease",
          }}
          title="Toggle 360 degree turntable rotation"
        >
          <span>🔄</span>
          <span>Turntable: {isAutoRotate ? "ON" : "OFF"}</span>
        </button>

        {/* Camera Angle Presets */}
        <div style={{ display: "flex", alignItems: "center", gap: "4px" }}>
          <button
            type="button"
            onClick={handleResetCamera}
            style={{
              padding: "5px 10px",
              fontSize: "0.72rem",
              fontWeight: 600,
              background: "rgba(15, 23, 42, 0.8)",
              color: "#cbd5e1",
              border: "1px solid rgba(255, 255, 255, 0.1)",
              borderRadius: "7px",
              cursor: "pointer",
              backdropFilter: "blur(6px)",
              display: "flex",
              alignItems: "center",
              gap: "4px",
            }}
            title="Reset camera back to default angle"
          >
            <span>🎯</span>
            <span>Reset</span>
          </button>
          <button
            type="button"
            onClick={handleTopDownCamera}
            style={{
              padding: "5px 10px",
              fontSize: "0.72rem",
              fontWeight: 600,
              background: "rgba(15, 23, 42, 0.8)",
              color: "#cbd5e1",
              border: "1px solid rgba(255, 255, 255, 0.1)",
              borderRadius: "7px",
              cursor: "pointer",
              backdropFilter: "blur(6px)",
              display: "flex",
              alignItems: "center",
              gap: "4px",
            }}
            title="Switch to top-down 2.5D perspective"
          >
            <span>📐</span>
            <span>Top</span>
          </button>
          <button
            type="button"
            onClick={handleSideAngleCamera}
            style={{
              padding: "5px 10px",
              fontSize: "0.72rem",
              fontWeight: 600,
              background: "rgba(15, 23, 42, 0.8)",
              color: "#cbd5e1",
              border: "1px solid rgba(255, 255, 255, 0.1)",
              borderRadius: "7px",
              cursor: "pointer",
              backdropFilter: "blur(6px)",
              display: "flex",
              alignItems: "center",
              gap: "4px",
            }}
            title="Switch to side angle perspective"
          >
            <span>👁️</span>
            <span>Side</span>
          </button>
        </div>
      </div>

      {/* Top Right: Interactive Glassmorphic Legend */}
      {showLegend && modelData.nodes.length > 0 && (
        <div
          style={{
            position: "absolute",
            top: "14px",
            right: "14px",
            maxHeight: "260px",
            width: "220px",
            overflowY: "auto",
            background: "rgba(15, 23, 42, 0.88)",
            backdropFilter: "blur(12px)",
            border: "1px solid rgba(255, 255, 255, 0.14)",
            borderRadius: "10px",
            padding: "10px 12px",
            display: "flex",
            flexDirection: "column",
            gap: "6px",
            zIndex: 15,
            boxShadow: "0 10px 30px rgba(0,0,0,0.5)",
          }}
        >
          <div
            style={{
              fontSize: "0.7rem",
              fontWeight: 700,
              textTransform: "uppercase",
              letterSpacing: "0.06em",
              color: "#94a3b8",
              borderBottom: "1px solid rgba(255, 255, 255, 0.08)",
              paddingBottom: "5px",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <span>Legend ({modelData.nodes.length})</span>
            <span>Share</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
            {modelData.nodes.map((node) => {
              const isHovered = hoveredNode?.id === node.id;
              return (
                <div
                  key={node.id}
                  onMouseEnter={() => handleLegendHover(node)}
                  onMouseLeave={handleLegendLeave}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "6px",
                    fontSize: "0.74rem",
                    padding: "4px 6px",
                    borderRadius: "6px",
                    background: isHovered ? "rgba(99, 102, 241, 0.25)" : "transparent",
                    border: `1px solid ${isHovered ? "rgba(99, 102, 241, 0.5)" : "transparent"}`,
                    cursor: "pointer",
                    transition: "all 0.15s ease",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: "7px", overflow: "hidden" }}>
                    <span
                      style={{
                        width: "10px",
                        height: "10px",
                        borderRadius: "50%",
                        background: node.color || "#6366f1",
                        flexShrink: 0,
                        boxShadow: isHovered ? `0 0 10px ${node.color}` : "none",
                      }}
                    />
                    <span
                      style={{
                        color: isHovered ? "#ffffff" : "#cbd5e1",
                        whiteSpace: "nowrap",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        maxWidth: "115px",
                        fontWeight: isHovered ? 700 : 500,
                      }}
                      title={node.category}
                    >
                      {node.category}
                    </span>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "4px", flexShrink: 0 }}>
                    <span style={{ color: "#94a3b8", fontSize: "0.7rem", fontFamily: "var(--font-mono, monospace)" }}>
                      {node.formatted_value}
                    </span>
                    {node.pct > 0 && (
                      <span
                        style={{
                          background: "rgba(99, 102, 241, 0.2)",
                          color: "#a5b4fc",
                          padding: "1px 5px",
                          borderRadius: "4px",
                          fontSize: "0.68rem",
                          fontWeight: 700,
                        }}
                      >
                        {node.pct}%
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Projected 3D Data Labels (Screen-space Overlay Pins) */}
      {showLabels &&
        projectedLabels.map((lbl) => {
          if (!lbl.visible) return null;
          const isTargetHovered = hoveredNode?.id === lbl.node.id;

          return (
            <div
              key={lbl.id}
              style={{
                position: "absolute",
                left: `${lbl.x}px`,
                top: `${lbl.y}px`,
                transform: "translate(-50%, -100%)",
                pointerEvents: "none",
                zIndex: isTargetHovered ? 25 : 20,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                transition: "transform 0.1s ease-out, opacity 0.15s ease",
              }}
            >
              <div
                style={{
                  padding: "4px 8px",
                  borderRadius: "7px",
                  background: isTargetHovered
                    ? "rgba(15, 23, 42, 0.98)"
                    : "rgba(10, 15, 30, 0.88)",
                  border: `1.5px solid ${isTargetHovered ? "#ffffff" : lbl.node.color || "#6366f1"}`,
                  color: "#f8fafc",
                  fontSize: "0.72rem",
                  fontWeight: 700,
                  whiteSpace: "nowrap",
                  boxShadow: isTargetHovered
                    ? `0 6px 18px rgba(0,0,0,0.7), 0 0 12px ${lbl.node.color}`
                    : "0 4px 12px rgba(0,0,0,0.5)",
                  backdropFilter: "blur(6px)",
                  display: "flex",
                  alignItems: "center",
                  gap: "6px",
                  transform: isTargetHovered ? "scale(1.08)" : "scale(1)",
                  transition: "transform 0.15s ease",
                }}
              >
                <span>{lbl.node.category}</span>
                <span
                  style={{
                    color: isTargetHovered ? "#38bdf8" : "#a5b4fc",
                    fontWeight: 800,
                    fontFamily: "var(--font-mono, monospace)",
                  }}
                >
                  {lbl.node.pct > 0 ? `${lbl.node.pct}%` : lbl.node.formatted_value}
                </span>
              </div>

              {/* Downward Anchor Pin */}
              <div
                style={{
                  width: "2px",
                  height: "8px",
                  background: lbl.node.color || "#6366f1",
                  boxShadow: "0 2px 4px rgba(0,0,0,0.4)",
                }}
              />
              <div
                style={{
                  width: "4px",
                  height: "4px",
                  borderRadius: "50%",
                  background: "#ffffff",
                  boxShadow: "0 0 4px #ffffff",
                }}
              />
            </div>
          );
        })}

      {/* Bottom Left: Axis & Metric Dimension Information */}
      <div
        style={{
          position: "absolute",
          bottom: "14px",
          left: "14px",
          display: "flex",
          alignItems: "center",
          gap: "8px",
          fontSize: "0.72rem",
          color: theme.palette.textSecondary,
          background: "rgba(15, 23, 42, 0.85)",
          padding: "5px 12px",
          borderRadius: "7px",
          border: "1px solid rgba(255, 255, 255, 0.1)",
          backdropFilter: "blur(6px)",
          zIndex: 10,
          boxShadow: "0 4px 12px rgba(0,0,0,0.3)",
        }}
      >
        {isPie ? (
          <>
            <span>
              <strong style={{ color: "#38bdf8" }}>🍕 Slices:</strong> {modelData.axes?.x_label || "Category"}
            </span>
            <span>•</span>
            <span>
              <strong style={{ color: "#10b981" }}>Metric (Volume/Angle):</strong> {modelData.axes?.y_label || "Value"}
            </span>
          </>
        ) : (
          <>
            <span>
              <strong style={{ color: "#38bdf8" }}>X:</strong> {modelData.axes?.x_label || "Category"}
            </span>
            <span>•</span>
            <span>
              <strong style={{ color: "#10b981" }}>Height (Y):</strong> {modelData.axes?.y_label || "Value"}
            </span>
            {modelData.axes?.z_label && modelData.axes?.z_label !== "Series" && (
              <>
                <span>•</span>
                <span>
                  <strong style={{ color: "#f59e0b" }}>Depth (Z):</strong> {modelData.axes.z_label}
                </span>
              </>
            )}
          </>
        )}
      </div>

      {/* Bottom Right: Mouse Interaction Guide */}
      <div
        style={{
          position: "absolute",
          bottom: "14px",
          right: "14px",
          fontSize: "0.7rem",
          color: "#94a3b8",
          background: "rgba(15, 23, 42, 0.85)",
          padding: "5px 12px",
          borderRadius: "7px",
          border: "1px solid rgba(255, 255, 255, 0.1)",
          backdropFilter: "blur(6px)",
          pointerEvents: "none",
          zIndex: 10,
          boxShadow: "0 4px 12px rgba(0,0,0,0.3)",
        }}
      >
        🖱️ Left Drag: Rotate • Scroll: Zoom • Right Drag: Pan
      </div>

      {/* Interactive Raycast Hover Tooltip */}
      {hoveredNode && tooltipPos && (
        <div
          style={{
            position: "absolute",
            left: `${Math.min(tooltipPos.x + 14, (containerRef.current?.clientWidth || 800) - 190)}px`,
            top: `${Math.max(14, tooltipPos.y - 70)}px`,
            background: "rgba(10, 15, 30, 0.96)",
            color: "#f8fafc",
            border: `1.5px solid ${hoveredNode.color || "#6366f1"}`,
            borderRadius: "9px",
            padding: "9px 13px",
            boxShadow: `0 12px 28px rgba(0, 0, 0, 0.6), 0 0 16px ${hoveredNode.color || "#6366f1"}40`,
            pointerEvents: "none",
            zIndex: 100,
            fontSize: "0.82rem",
            minWidth: "150px",
            backdropFilter: "blur(10px)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "7px", marginBottom: "5px" }}>
            <span
              style={{
                width: "9px",
                height: "9px",
                borderRadius: "50%",
                background: hoveredNode.color || "#6366f1",
                boxShadow: `0 0 6px ${hoveredNode.color || "#6366f1"}`,
              }}
            />
            <strong style={{ fontSize: "0.88rem" }}>{hoveredNode.category}</strong>
          </div>
          {hoveredNode.series && hoveredNode.series !== "Metric" && hoveredNode.series !== "Default" && (
            <div style={{ color: "#94a3b8", fontSize: "0.75rem", marginBottom: "3px" }}>
              Series: {hoveredNode.series}
            </div>
          )}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "10px", marginTop: "2px" }}>
            <span style={{ color: "#94a3b8" }}>Value:</span>
            <strong style={{ color: "#38bdf8", fontSize: "0.98rem", fontFamily: "var(--font-mono, monospace)" }}>
              {hoveredNode.formatted_value}
            </strong>
          </div>
          {hoveredNode.pct > 0 && (
            <div style={{ display: "flex", justifyContent: "space-between", color: "#a5b4fc", fontSize: "0.74rem", marginTop: "2px" }}>
              <span>Share:</span>
              <strong style={{ fontWeight: 700 }}>{hoveredNode.pct}%</strong>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
