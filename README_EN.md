# Photo to Pindou Skill

English · [简体中文](README.md)

[![Codex Skill](https://img.shields.io/badge/Codex-Skill-294A3A.svg)](SKILL.md)
[![MARD Palette](https://img.shields.io/badge/MARD-289%20colors-C9A227.svg)](references/mard-289.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-CFAFB8.svg)](LICENSE)

A Codex skill that turns photos, screenshots, pets, food, characters, portraits, and architecture into buildable fuse-bead patterns or realistic lifestyle mockups.

Instead of applying a generic pixel effect, the skill first identifies the subject, action, container, attachment points, fragile structures, and defining visual anchors. It then chooses an output that can both read clearly on screen and make sense as a physical bead craft.

## What makes it different?

| Capability | What it does |
| --- | --- |
| Subject understanding | Reads people, pets, food, objects, architecture, actions, containers, and defining visual anchors |
| Buildable structure | Checks horns, ears, tails, limbs, openings, bridges, weight, and attachment points |
| Real bead material | Preserves an orthogonal grid, cylindrical plastic beads, center holes, slight fusing, thickness, and shadows |
| Semantic interaction | Chooses hand-held, bowl-supported, bag charm, keychain, felt-board, magnet, or suspended scenes based on the subject |
| Craft-sharing aesthetic | Uses a natural feminine hand by default and derives complete, understated nail colors from the bead palette |
| Construction charts | Maps to a 289-color MARD palette with grid references, color codes, and bead counts |
| Flexible inputs | Handles ordinary photos, HEIC, phone screenshots, film stills, illustrations, memes, architecture, and wide landscapes |
| Share-ready sets | Can produce a transparent bead master, lifestyle scenes, and borderless before/after comparisons |

## Output modes

- `chart`: MARD-coded construction chart, grid references, and bill of materials.
- `preview`: deterministic fuse-bead preview.
- `lifestyle`: transparent bead master plus realistic interactive scene.
- `pack`: cleaned source, transparent master, one or two lifestyle scenes, and a borderless comparison; chart optional.

## Usage

After installation, attach an image you are allowed to use and describe the result you want:

```text
$photo-to-pindou Turn this photo into a buildable MARD pattern using no more than 18 colors.
```

```text
$photo-to-pindou Make this character into a small suspended fuse-bead keychain, held by its metal ring with a natural feminine hand.
```

```text
$photo-to-pindou Turn this bowl of food into bead art, support it naturally with both hands, and create a social-ready lifestyle scene.
```

```text
$photo-to-pindou Remove the black borders from this film screenshot, then create a transparent bead master and a borderless comparison.
```

If no mode is specified, the skill uses intent such as “pattern, color code, bead count” or “realistic, bag charm, hand-held, scene” to choose the workflow.

## Working principles

- Clean screenshot borders and gallery UI before interpreting the subject; preserve the original aspect ratio unless a square is genuinely needed.
- Treat construction charts and photorealistic mockups as different outputs with different requirements.
- Once approved, the transparent bead subject becomes a master for later scenes; facial features, colors, bead holes, and pixel positions remain locked.
- Choose interaction from the subject: support bowls from below, suspend open-arm poses, use small portraits as charms, and show heavy pieces on two hands or felt boards.
- A suspended piece must visibly clear the surface, with physically plausible hardware, tension, and shadow.
- Never overwrite the source or an approved version; revise only the requested variable.

See [Lifestyle Image Generation Guide](references/lifestyle-imagegen.md) for detailed scene prompts and quality checks.

## Before & After gallery

From drinks, bouquets, and cakes to portraits, characters, architecture, and wide landscapes, the skill changes its simplification and presentation strategy to fit the subject.

[Explore all eight cases with transformation notes and design rationale →](examples/README_EN.md)

| Lemon sparkling drink | Colosseum travel portrait |
| --- | --- |
| [![Lemon drink bead-art comparison](examples/assets/01-lemon-drink-before-after.jpg)](examples/README_EN.md#01--lemon-sparkling-drink) | [![Colosseum portrait bead-art comparison](examples/assets/06-colosseum-portrait-before-after.jpg)](examples/README_EN.md#06--colosseum-travel-portrait) |

## Installation

### Option 1: Download ZIP

1. Select the green `Code` button and choose `Download ZIP`.
2. Extract the archive and rename the folder to `photo-to-pindou`.
3. Move it into the Codex Skills directory:
   - macOS / Linux: `~/.codex/skills/`
   - Windows: `%USERPROFILE%\.codex\skills\`
4. Quit and restart Codex.

After installation, `~/.codex/skills/photo-to-pindou/SKILL.md` should exist.

### Option 2: Git

```bash
git clone https://github.com/TrinityYao54/photo-to-pindou.git ~/.codex/skills/photo-to-pindou
```

To update an existing installation:

```bash
cd ~/.codex/skills/photo-to-pindou
git pull
```

### Uninstall

Quit Codex, delete `photo-to-pindou` from `.codex/skills/`, and restart Codex. Removing the skill does not delete source images or exported work.

## Optional local tools

The skill can use available image generation/editing tools for realistic scenes and includes deterministic Python helpers for normalization, preparation, MARD conversion, alpha extraction, fallback previews, and borderless comparisons.

Install their dependencies with:

```bash
python3 -m pip install -r requirements.txt
```

## Repository layout

```text
photo-to-pindou/
├── SKILL.md
├── agents/
├── evals/
├── examples/
│   ├── assets/
│   ├── README.md
│   └── README_EN.md
├── references/
├── scripts/
├── requirements.txt
├── README.md
├── README_EN.md
├── SECURITY.md
├── CHANGELOG.md
├── LICENSE
└── .gitignore
```

## Privacy and copyright

The `examples/` folder contains only web-sized cases explicitly authorized by the repository owner for public display. Their original EXIF/GPS metadata has been removed, and the images are not licensed under the MIT License. Do not commit other private images, original metadata, or unauthorized material to a public repository.

Film, animation, and game imagery may constitute derivative material. Personal crafting and sharing, selling patterns, and commercial use carry different risks; confirm the necessary rights before public or commercial use.

See [Security and Privacy](SECURITY.md) for details.

## License

Skill instructions, configuration, documentation, and scripts are released under the [MIT License](LICENSE). MARD trademarks and third-party materials remain the property of their respective owners.
