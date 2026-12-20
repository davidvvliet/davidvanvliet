"use client";

import Image from "next/image";
import { usePageStore } from "../store/pageStore";
import { Component, createRef, type ReactNode } from "react";
import styles from "./SceneBoundary.module.css";

// Check once before importing either Three bundle. A browser can expose the
// WebGL APIs while declining to give a canvas a context.
let supported: boolean | undefined;
function canRender() {
  if (supported !== undefined) return supported;
  try {
    const gl = document.createElement("canvas").getContext("webgl2", { antialias: true });
    supported = !!gl && !gl.isContextLost();
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
  } catch {
    supported = false;
  }
  return supported;
}

type Props = { className: string; children: ReactNode; fallback: ReactNode };
type State = { status: "checking" | "ready" | "failed" };

// Keep each renderer independent. The terminal, reading panel, photos and
// record link all live outside the part that may be replaced.
export class SceneBoundary extends Component<Props, State> {
  state: State = { status: "checking" };
  private host = createRef<HTMLDivElement>();
  private fail = () => this.setState({ status: "failed" });

  static getDerivedStateFromError(): State {
    return { status: "failed" };
  }

  componentDidMount() {
    // WebGL context events don't bubble. Start capturing before the child
    // mounts so this works for both raw Three and React Three Fiber canvases.
    const host = this.host.current!;
    host.addEventListener("webglcontextlost", this.fail, true);
    host.addEventListener("webglcontextcreationerror", this.fail, true);
    this.setState({ status: canRender() ? "ready" : "failed" });
  }

  componentWillUnmount() {
    this.host.current?.removeEventListener("webglcontextlost", this.fail, true);
    this.host.current?.removeEventListener("webglcontextcreationerror", this.fail, true);
  }

  render() {
    const { className, children, fallback } = this.props;
    return (
      <div className={className} ref={this.host}>
        {this.state.status === "failed" ? fallback : this.state.status === "ready" ? children : null}
      </div>
    );
  }
}

const stills = {
  cassini: ['Cassini–Huygens', 'Titan · 14 January 2005 · ESA/NASA/University of Arizona', '/missions/cassini/PIA07235.jpg', 'The Huygens descent camera’s mosaic of Titan’s channels and plains'],
  apollo11: ['Apollo 11', 'Armstrong, Collins and Aldrin · NASA', '/apollo11-crew.jpg', 'The Apollo 11 crew'],
  artemis2: ['Artemis II', 'The Moon from Orion · NASA', '/artemis2-moon.jpg', 'The Moon photographed from Orion'],
  voyager1: ['Voyager 1', '16 November 1980 · NASA/JPL', '/voyager1-saturn-crescent.jpg', 'Crescent Saturn and its rings'],
  voyager2: ['Voyager 2', '25 August 1989 · NASA/JPL', '/voyager2-neptune-clouds.jpg', 'Cloud shadows on Neptune'],
};
function SceneStill({ aether }: { aether: boolean }) {
  const id = usePageStore(s => s.trackRequest?.id);
  const still = id && Object.hasOwn(stills, id) ? stills[id as keyof typeof stills] : null;
  if (still) return (
    <figure className={styles.still}>
      <figcaption><span>{still[0]}</span>{still[1]}</figcaption>
      <div className={styles.frame}>
        <Image fill unoptimized src={still[2]} alt={still[3]} />
      </div>
      <span role="status">3D unavailable. Type “launch off” to return.</span>
    </figure>
  );
  return (
    <figure className={styles.still}>
      <figcaption>
        <span>{aether ? "Altair Aether" : "Saturn"}</span>
        {aether ? "Lunar south pole" : "Voyager 1 · 16 November 1980 · NASA/JPL"}
      </figcaption>
      <div className={styles.frame}>
        <Image fill unoptimized
          src={aether ? "/models/aether-launch/pad.webp" : "/voyager1-saturn-crescent.jpg"}
          alt={aether ? "Aether on the lunar launch track" : "Crescent Saturn casting a shadow across its rings"}
        />
      </div>
      <span role="status">{aether ? "3D launch unavailable. Type “launch off” to return." : "Interactive solar system unavailable."}</span>
    </figure>
  );
}

export function HomeScene({ aether, children, className }: Omit<Props, "fallback"> & { aether: boolean }) {
  return (
    <SceneBoundary key={aether ? "aether" : "solar"} className={className} fallback={<SceneStill aether={aether} />}>
      {children}
    </SceneBoundary>
  );
}
