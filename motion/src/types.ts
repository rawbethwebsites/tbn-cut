export type Word = { w: string; s: number; e: number; br?: boolean; y?: number; c?: string }; // c: this word's own accent (song teasers: matched to the shot)

export type Beat = { sfx?: string } & (
  | { type: "hook"; s: number; e: number; text: string }
  | { type: "keyword"; s: number; e: number; text: string; icon?: string }
  | { type: "list"; s: number; e: number; text: string; items: string[]; at?: number[] }
  | { type: "stat"; s: number; e: number; text: string; value: number; prefix?: string; suffix?: string }
  | { type: "cutaway"; s: number; e: number; text: string; sub?: string; icon?: string }
  | { type: "versus"; s: number; e: number; text: string; a: string; b: string }
  | { type: "quote"; s: number; e: number; text: string }
  | { type: "broll"; s: number; e: number; text: string; src: string }
  | { type: "screen"; s: number; e: number; text: string; src: string }
  | { type: "reps"; s: number; e: number; text: string; at: number[]; start: number }
  | { type: "replay"; s: number; e: number; text: string }
  | { type: "draw"; s: number; e: number; text: string; kind: string; sub?: string; items?: string[]; at?: number[]; n?: number; place?: "top" | "mid" });

export type Style = {
  accent: string;
  ink: string;
  boxBg?: string; // fill of keyword pills / title chips (brand colour); defaults to accent
  boxInk?: string; // text on those boxes; defaults to ink
  boxBorder?: string; // optional edge colour
  font: "Montserrat" | "Inter" | "Poppins";
  captionSize: number;
  captionY: number; // 0-1 from top, centre of the caption block
  maxWords: number;
  progressBar: boolean;
  uppercase?: boolean;
  text?: string; // caption colour (spoken word uses accent)
  sfx?: boolean;
  transition?: "punch" | "whip" | "none"; // effect on every cut // a pop / whoosh / impact on each graphic (default on)
  graphicsAt?: "top" | "bottom" | "panel";
  layout?: "full" | "editorial"; // editorial = face in a card on a cream page, graphics in a numbered panel // where card graphics sit; captions take the other side
  captionMode?: "move" | "fixed" | "clean"; // move = TBN house (jumps around the face), fixed = one spot
};

export type EditProps = {
  video: string; // file inside public/
  fps: number;
  durationInFrames: number;
  words: Word[];
  beats: Beat[];
  style: Style;
  face?: { top: number; bottom: number } | null;
  width?: number; // output size, default 1080x1920
  height?: number;
  cam?: { s: number; e: number; z: [number, number]; x: [number, number]; y: [number, number] }[]; // slow camera moves over the footage (scale, px offsets)
  chapters?: import("./Chapters").Chapter[]; // giant section words behind the speaker
  endcard?: import("./Chapters").EndCard; // animated brand end card from endcard.s
  person?: string; // speaker cutout with alpha (file inside public/): drawn over the graphics, under the captions
  cuts?: number[]; // seconds where one cut ends and the next begins // band the speaker's face fills (0-1 of height)
};

export const defaultStyle: Style = {
  accent: "#41B06E",
  ink: "#141E46",
  font: "Poppins",
  captionSize: 70,
  captionY: 0.76,
  maxWords: 5,
  progressBar: true,
};
