# Proposal

## Why

A test tries a few inputs. For a rule whose edge cases are easy to miss, a maintainer wants to know that the rule holds
for every input, and that their Python or TypeScript code follows it. Earnest can already check a mathematical proof,
but only of one built-in example, a counter that is not part of anybody's project.

No mature tool proves existing Python or TypeScript code correct. A smaller promise can be kept: a person
approves a short model of the rule, a proof checker confirms that the rule holds for every input of that model, and
Earnest checks that the project's own tests compare the real code with the model's answers.

## What Changes

- A requirement can ask for a proof beside its tests. A project that never asks for one installs nothing and keeps its
  results.
- A person approves the model, the rule, examples that the rule must accept and reject, and a fixed list of inputs. The
  approval stops counting as soon as any of these, the requirement or its scenarios change.
- Earnest has the proof checked against the approved rule, in isolation from the project and the user's own files.
- Earnest saves the model's answer to each input. The project's ordinary tests compare the real code with these answers.
- Earnest changes one answer at a time and runs the tests again. A test that still passes did not compare that answer,
  so the requirement fails.
- The report states two separate facts: the rule is proved about the model, and a linked test failed when each saved
  answer was changed. It never says that the code is proved.
- **BREAKING**: the capacity counter becomes an ordinary example project of this feature. The code and the requirements
  that exist only for it are retired.

The owner chose this promise on 2026-12-25 on a card that said: "I write the design and you allow Lean checks on users'
own models. Nothing gets built or downloaded yet." It widens the earlier rule, which limited Lean to the
capacity counter ([decision](design/architecture.md#d1)). The owner has not yet seen this proposal and has not approved
building it ([open approvals](design/architecture.md#open-approvals)).

## Who it is for

- **The repo maintainer** owns the specs, approves the model and decides what an unproved rule means for a release.
- **The coding agent** writes the proof, the code and the tests, and corrects its work from the findings. It never
  writes or approves an approval line.
- **The CI pipeline** repeats the check without a person present and acts on its exit code.

## Success criteria

### SC1

With a current approval, a sound proof is accepted and the report says that the rule is proved about the model. A proof
that is missing, skips a step, adds an assumption or proves another rule fails its requirement.

### SC2

A change to the requirement's wording, a scenario, the model file, the permitted assumptions or the proof checker's
version makes the approval stale. The requirement then fails and the report prints the line that a person can approve.
Restoring the old content makes the old approval count again. Dropping the request for a proof while the approval or the
proof files remain is an error.

### SC3

A rule that rejects an example it must accept, or accepts one it must reject, fails its requirement. So does a model
file without an example of each kind.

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

A project that asks for no proof gets the same findings, exit codes and saved evidence as before, without a new tool.
A project that asks for one cannot pass when the proof checker or its isolation is unavailable.

### SC9

The capacity counter passes through the same command as any other project, and the code that existed only for it is gone.
Earnest's own code is then smaller than before the feature.

## Scope

- Rules about a pure function: one input value gives one output value. An input can be a tuple, so a function with
  several arguments fits.
- Requirements with linked tests in pytest or Jest, in the main specs or one selected open change.
- One model for one requirement, in one file that needs nothing beyond the proof checker's own libraries.
- Linux, as a user without administrator rights.
- The evidence rules are fixed. No setting relaxes them.

## Future directions

- macOS, once a stable release of the proof checker isolates a proof there.
- Shared model files, models with state, and third-party proof libraries.
- Random inputs beside the fixed list.
- Translating a function into the proof language, or generating the code from it.

## Capabilities

This change plans the feature and holds its design. The build changes that follow name the capabilities.

## Impact

- **Users**: nothing changes without the new word in a requirement's `Needs:` line. With it, a project gains three
  small files for each such requirement and needs Lean on the machine that runs `earnest check`.
- **Reports**: one new kind of note. The exit codes keep their meaning.
- **Saved results**: the entry of a requirement that asks for a proof gains one part. All other entries stay the same.
- **This repository**: the capacity example, its two specs, its tests and its CI step change in the last build change.
