// The contract with core/animate.py: scenes already resolved to frames.

export type Comp = {
  id: string;
  kind:
    | 'headline' | 'terminal' | 'pill' | 'icon' | 'counter' | 'chart' | 'beam' | 'image'
    | 'photo' | 'chip' | 'laptop' | 'phone' | 'stack' | 'nodes';
  x?: number;
  y?: number;
  w?: number;
  z?: number;
  rx?: number;
  rz?: number;
  text?: string;
  highlight?: string;
  value?: number;
  prefix?: string;
  suffix?: string;
  src?: string;
  layers?: string[];
  items?: string[];
  to?: string;
  from?: string;
  screen?: string;
  cores?: number;
  label?: string;
};

export type Action = {target: string; move: string; from: number; duration: number; result: string};

export type MotionScene = {
  beat: string;
  from: number;
  duration: number;
  camera: string;
  components: Comp[];
  actions: Action[];
  words: {text: string; from: number}[];
};

export type AnimateProps = {
  fps: number;
  width: number;
  height: number;
  durationInFrames: number;
  theme: 'space' | 'paper' | 'dark';
  accent: string;
  scenes: MotionScene[];
};

// Where a component is and what its moves have done to it, on one frame.
export type State = {
  visible: boolean;
  opacity: number;
  tx: number;
  ty: number;
  tz: number;
  rx: number;
  ry: number;
  rz: number;
  scale: number;
  bright: number; // added brightness, 0 = none
  glow: number; // 0..1
  explode: number; // 0..1, parts apart
  type: number; // 0..1 typed
  draw: number; // 0..1 drawn
  count: number; // 0..1 counted
  highlight: number; // 0..1
  light: number; // 0..1 lit
  connect: number; // 0..1
  shine: number; // -1 none, else sweep position 0..1
  sparks: number[]; // progress of each live spark
};
