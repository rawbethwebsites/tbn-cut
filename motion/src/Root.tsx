import { MyComposition } from "./Composition";
import { ExplainerComposition } from "./Explainer";
import { CutawayComposition } from "./Cutaway";
import { PuzzleHookComposition } from "./PuzzleHook";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <MyComposition />
      <ExplainerComposition />
      <CutawayComposition />
      <PuzzleHookComposition />
    </>
  );
};
