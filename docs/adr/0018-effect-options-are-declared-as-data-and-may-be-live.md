# Effect options are declared as data, checked when an effect starts, and may be live

Each effect declares its **Effect options** as data: an **Effect pack** in its **Pack manifest**, `effects.json`, under an `effects` section keyed by item name, and a scene in `scene.json` for its **Scene-local effects**. A declaration reuses ADR-0003's Setting declaration (a type, a default unless the option is required, a description) and adds an optional `min`/`max` and a `live` flag. `set_effect` and `add_effect` check a rule's options against the declaration and fill the defaults; `EffectReceipt.set_option` changes a live option on the running effect, without a rebuild. This extends ADR-0003, whose "Effect packs declare no Settings" still holds: options are per-call values that rules pass, not start-up configuration.

Before this change, a builder read each option with a default in code. A mistyped key in a rule silently read as the default, nothing listed what an effect accepted (#1524), and a rule could change a running effect only by re-issuing `set_effect`, which rebuilt it (#389).

## Considered Options

- **Declare options in Python, on the builder, like verbs (ADR-0006).** The declaration sits beside the code that reads it, and a scene-local wrapper declares only what it exposes. But it differs from how scenes and Rule packs declare Settings, and a tool, or a rule author without a third-party pack's source on their path, can read the declarations only by importing the pack's code.
- **A config class per effect that callers fill in.** mypy would catch a typo at commit, but every rule would import the pack's module, which ties it to the pack's code and not to the effect name the catalog resolves, and a rule using a third-party pack fails type checking without its source.
- **Declare options as data in the manifests (chosen).** Rules already pass options by name as a dict, so no rule imports pack code. Declarations sit where Settings sit, and the scan can check option dicts that are themselves data, such as the lobby's `entries` Setting. The cost, accepted: a scene states its scene-local effects' options in `scene.json`, away from their code, which is the restating ADR-0006 avoided for verbs. Verbs differ: they are keys an emitter's code uses, while options are values a rule passes by name.

## Consequences

- Checks run when an effect starts and when a live option is set, never per frame. An undeclared option, a wrong type or a missing required option raises an **EffectOptionError**; a value outside the range is clamped, because such values usually come from arithmetic, such as `hitpoints / max` giving `1.0000001`. `set_option` on a build-time or undeclared option raises; on a stopped receipt it does nothing. An effect with no live options rejects every `set_option`.
- `receipt.brightness` and `receipt.loudness` clamp to `[0.0, 1.0]` as well, where they used to raise.
- A default lives only in its declaration; a builder reads an option with no default of its own.
- `level` is reserved by the engine, as the **Effect Level** defines it; an effect never declares it.
- A wrapper declares only the options it exposes, and none the effect it wraps declares. The options it fixes are checked against that effect's declaration once, when the engine first resolves the wrapper, and are never clamped: an out-of-range one is an error. Options a wrapper derives from its own when it builds are not checked; tests pin them at the limits of the options they come from.
- An Effect pack's options are part of its versioned interface (ADR-0017):
  - **Minor bump:** adding an option that has a default, or making an option live.
  - **Major bump:** adding a required option; removing, renaming or retyping one; narrowing its range; or making a live option build-time.
- A scene-local effect's options have no version, as the effect has none.
