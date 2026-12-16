# Rules stop the effects they add

A rule that starts an effect with `add_effect` keeps its **EffectReceipt** and stops the effect itself, in plain view, such as in its phase's `on_exit`. The engine does no hidden lifetime management of effects on phase transitions, even though the stop code repeats across scenes. At `16c13d3`, Red Light Green Light's `RlglRedRule.on_exit` and `RlglGreenRule.on_exit` call `RlglPhaseState.stop_music()`, Tag's `TagPlayingRule.on_exit` stops its receipts and its buff scope, and hardware_test's `HwModeRule._advance_mode` stops `Scope.ALL` before it transitions.

An effect that the next phase's `set_effect` replaces needs no explicit stop. That replacement is not hidden behaviour: the call names it, and an **EffectReceipt** already stops when its effect is replaced on all its keys. Tag's `TagGameOverRule` relies on this for its looping fire, and #1569 will rely on it when it merges RLGL's light and music into one effect.

This decision is for now. It may be revisited, for example if many more scenes repeat the same stop pattern or a missed stop leaks an effect across a phase.

## Considered Options

- **Phases own the lifetime of their effects (rejected, 2026-12-16).** `engine/phase.py` would record the receipts each phase started and stop them on phase exit, replacing each scene's hand-written stops. The maintainer judged it deepening for its own sake: the engine would do things a reader of the rule cannot see, so a phase's effects would stop in ways that are not obvious and may surprise.
- **Each rule stops what it adds (chosen).** The stop sits next to the start, in the rule's own code, at the cost of some repeated stop code.
