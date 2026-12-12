# 2D rig

**Finishing Studio → 2D rig** animates a cut-out character. You build the character from parts on joints, then pose those parts over time. Studio computes every frame. The browser preview and the HyperFrames render use the same frames, so what you scrub is what renders.

![The rig editor with the walking figure, its measurements and a rendered WebM](screenshots/rig.png)

## Building a rig

- **Parts and joints.** Each part hangs from a parent at a joint position, or is a root placed on the canvas. Its geometry is either a polygon outline (points around the joint) or an ellipse. Parts are layered by number. Removing a part also removes everything that hangs from it.
- **Poses.** A part's track holds keys at times. Each key sets an angle, an offset across and down, and a scale. Between keys, motion eases in and out, moves evenly, or holds and then jumps.
- **Drawing interpolation.** A key can redraw a polygon part with the same number of points. The inbetweens morph from one outline to the next.
- **Cycles.** **Repeat every** loops a track. The last key flows back into the first, so a one-second stride repeats for as long as the rig runs.
- **Contacts.** A contact keeps a point of a part (a heel, a hand on a rail) where it was when the contact began. Studio moves the whole character instead, so planted feet carry a walk across the frame. **Repeat every** plants it again each cycle.
- **Follow-through.** A spring makes a part lag its parent's turning and settle afterwards, like hair, a tail or a sleeve. Stiffness, damping and a limit in degrees shape it.

**Start from the walking figure** loads a starter rig: a 12-part figure with a one-second walk cycle, alternating heel plants, knee bends, a breathing torso redraw and a swinging ponytail.

Save the rig to keep it in the project as `<name>.rig.json` next to the other source files. **Render saved rig** queues a HyperFrames render as WebM with transparency or as MP4. Leave the background empty for a transparent overlay.

## Checks

The preview line and each render report give the frame count and how far the character travelled. They also give how far any planted point slipped while planted, which should stay near zero.

| Check | Result (12 December 2026) |
| --- | --- |
| Walking figure, 3 s at 30 fps | 91 frames. The figure walked 584 px to the right, and the heels slipped at most 0.009 px across 6 plants. |
| Longer stride edited in the browser (thighs ±30°) | Travel rose to 719 px, and slip stayed at 0.01 px. The rig was saved and rendered as WebM in 18 s with HyperFrames 0.10.35. |
| Unit tests (`tests/test_rig.py`) | Easing, holds, cycle wrap, outline morphs, spring lag and overshoot, parent loops, unknown parts, mismatched redraws, a self-contained composition with one keyframe per frame per part, and the save, open, evaluate and render routes. |
| Browser test (`studio-web/e2e/rig.spec.ts`) | Starts from the walking figure, edits two keys, scrubs, saves, renders and opens the report. Passes with no axe violations. |

## How it renders

Each part becomes one SVG shape with a CSS animation of its world transform, one keyframe per frame (and its outline for redrawn parts). The composition carries the Studio content-security policy and no scripts. HyperFrames seeks every frame by time, so renders follow the same frames as the preview (see [HyperFrames safety](../auto-editor.md#hyperframes-safety)).

## Limits

- Parts are polygons and ellipses. Drawn image parts and texture swaps are not supported.
- There is no inverse kinematics. Contacts move the whole character to keep a point planted; they do not bend the leg to reach the ground.
- Geometry and keys are edited as numbers and point lists. You click a part in the preview to select it, but there are no drag handles.
- At most 30 parts and 20 seconds at up to 30 fps.
