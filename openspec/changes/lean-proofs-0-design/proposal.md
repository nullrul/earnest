# Proposal

## Why

A test tries a few inputs. For a rule whose edge cases are easy to miss, a maintainer wants to know that the rule holds
for every input, and that their Python or TypeScript code follows it. Earnest can already check a mathematical proof,
but only of one built-in example, a counter that is not part of anybody's project.

No mature tool proves existing Python or TypeScript code correct. A smaller promise can be kept: a short model states the
rule, a proof checker confirms that the rule holds for every input of that model, and Earnest checks that the project's
own tests compare the real code with the model's answers.

## What Changes

- Proof is part of the check of every requirement. Nobody has to ask for it, and no setting turns it off.
- The coding agent writes the model, its proof and its examples, as it writes the tests. Each model starts with a summary in
  plain words, which the report repeats as its author's words, so that a person can inspect it without knowing the proof
  language.
- A requirement without a model passes with a warning that says it was not proved. Some requirements cannot be proved.
- A model that exists is checked in full. The proof checker judges the proof, in a sandbox that hides the project and the
  user's home folder. The project's judge then confirms that the model states the requirement and its scenarios. It is not
  shown the code.
- Earnest saves the model's answer to each input. The project's ordinary tests compare the real code with these answers.
- Earnest changes one answer at a time and runs the tests again. A test that still passes did not compare that answer,
  so the requirement fails.
- The report states two separate facts: the rule is proved about the model, and a linked test failed when each saved
  answer was changed. It never says that the code is proved.
- **BREAKING**: the capacity counter becomes an ordinary example project of this feature. The code and the requirements
  that exist only for it are retired.

The owner decided the promise and these defaults on 2026-12-25 ([promise](design/architecture.md#d1),
[default and warning](design/architecture.md#d2), [no approval of models](design/architecture.md#d5)), and approved building it
on the same day ([approvals](design/architecture.md#open-approvals)).

## Who it is for

- **The repo maintainer** owns the specs, may inspect a model through its summary and examples, and decides what an unproved
  requirement means for a release.
- **The coding agent** writes the model, the proof, the code and the tests, and corrects its work from the findings.
- **The CI pipeline** repeats the check without a person present and acts on its exit code.

## Success criteria

### SC1

A sound proof is accepted, and the report says that the rule is proved about the model. It repeats the model's summary as its
author's words and says whether the judge confirmed them. A proof that skips a step, adds an assumption or proves another
rule fails its requirement. So does a model without a proof.

### SC2

A requirement without a model passes with a warning that it was not proved, and the summary counts these requirements. A
project without any model needs no new tool. When a model exists and the proof checker or its isolation cannot run, the
check says so with the exit code of a check that could not run. That is neither a pass nor a warning.

### SC3

A model that gives another result than one of its scenario examples, or a rule that accepts a result it must reject,
fails its requirement. A scenario without an example is a warning that names it. Proof files under an ID that no requirement
has are an error.

### SC4

A planted bug in Python code makes the linked comparison test fail. The same report still says that the rule is proved
about the model, and nowhere that the code is proved.

### SC5

The same holds for TypeScript code tested with Jest.

### SC6

A requirement fails when none of its linked tests fails an assertion of its own after one saved answer is changed, and the
finding names the input. A crash on the changed answer, or an assertion inside the production code, does not count.

### SC7

A missing, outdated or hand-edited answers file cannot support a pass.

### SC8

A model counts only when the judge confirms that it states the requirement and its scenarios, without having been shown the
code. A model that the judge refuses fails its requirement. A change to the requirement, a scenario or the model asks again.
Once a completed check has saved a refusal, no later check asks that judge the unchanged question again in that scope.

### SC9

The capacity counter passes through the same command as any other project, and the code that existed only for it is gone.
Earnest's own code is then smaller than before the feature.

## Scope

- Rules about a pure function: one input value gives one output value. An input can be a tuple, so a function with
  several arguments fits.
- Requirements with linked tests in pytest or Jest, in the main specs or one selected open change.
- At most one model for one requirement, in one file that needs nothing beyond the proof checker's own libraries.
- Projects with a model: Linux, as a user without administrator rights. Projects without one: wherever Earnest runs today.
- The evidence rules are fixed. No setting relaxes them.

## Future directions

- macOS, once a stable release of the proof checker isolates a proof there.
- Checking a model when Earnest runs as an administrator, as in containers and cloud sessions, by starting the proof checker
  as an unprivileged user. Until then this is refused.
- Shared model files, models with state, and third-party proof libraries.
- Random inputs beside the fixed list.
- Translating a function into the proof language, or generating the code from it.

## Capabilities

This change plans the feature and holds its design. The build changes that follow name the capabilities.

## Impact

- **Users**: each requirement without a model gains a warning. Exit codes and levels of existing projects stay as they
  are. Writing the first model makes Lean necessary on every machine that runs `earnest check` for that project. On
  Ubuntu 24.04 an administrator also has to allow its sandbox once.
- **Reports**: one new kind of note and one new kind of warning. The exit codes keep their meaning.
- **Saved results**: the judge's answers about models are saved beside its other answers. The evidence of a requirement with
  a model is also bound to its answers file. All other entries stay the same.
- **This repository**: its 88 requirements start with a warning. The capacity example, its two specs, its tests and
  its CI step change in the last build change.
