# Pollinations Lab — Blender extension

[![Made with Pollinations](https://raw.githubusercontent.com/pollinations/pollinations/main/packages/ui/src/brand/badge-made-with.svg)](https://pollinations.ai/?ref=badge)


Generate **textures, reference images and HDRIs** inside Blender from a
one-line prompt. Sign in with Pollinations and every generation bills your
own balance — the token stays on your machine and is sent only to
`gen.pollinations.ai`.

Built for [Pollinations](https://gen.pollinations.ai) quest #22484.

A finished render — the cube textured with a generated bronze engraving,
lit by a generated HDRI:

![A cube textured by Pollinations Lab, lit by a generated HDRI](screenshots/proof-render.png)

## Install

Requires Blender 4.2+ (tested on Blender 5.0).

1. Download `pollinations_lab-1.0.0.zip` from
   [Releases](https://github.com/rizalaslams/pollinations-blender/releases).
2. In Blender: **Edit ▸ Preferences ▸ Add-ons ▸ ▾ Install from Disk…** and
   pick the zip.
3. Enable **Pollinations Lab**.

Or from the command line:

```bash
blender --command extension install-file -r user_default pollinations_lab-1.0.0.zip
```

## The complete workflow

1. **Allow online access** — Blender blocks internet access by default.
   In **Edit ▸ Preferences ▸ Save & Load**, tick **Allow Online Access**
   (once — Blender remembers it).
3. **Sign in** — in the 3D Viewport, open the sidebar (`N` key) ▸ the
   **Pollinations** tab ▸ press **Connect**. Your browser opens the
   Pollinations approval page; approve once and the lab stores your token
   locally. Free models work with quest credit; heavier features bill your
   own balance. (Revoke any time from your Pollinations dashboard or the
   panel's Sign out.)
3. **Type a prompt** — for example
   `weathered bronze knight armor with ornate engravings`.
4. **Texture on Selected** — select a mesh, press the button. The lab
   generates a seamless tileable texture and wires it straight into the
   object's Principled BSDF as an image texture.
5. **Reference Image** — adds a viewport image empty with a generated
   reference frame, the classic artist's mood-board move.
6. **HDRI World** — generates an equirectangular environment and sets it as
   the world background with one click.

Every request runs on a background thread, so Blender never freezes; the
panel reports progress until the print is done.

## Models

| Feature | Model | Billing |
|---|---|---|
| All three generators | `flux` | `paid_only: false` — works with quest credit |
| (optional later) 3D from prompt | paid models | your balance |

The token comes from the official device-flow sign-in (the same flow the
`polli` CLI uses) and is sent only to `gen.pollinations.ai`.

## Development

```bash
blender --command extension build --source-dir pollinations_lab --output-dir dist
blender --command extension install-file -r user_default dist/pollinations_lab-1.0.0.zip
POLLAB_TOKEN=<token> xvfb-run -a blender --python tests/gui_test.py
```

`tests/gui_test.py` drives all three operators through the real async path
under Xvfb and prints PASS/FAIL per stage.

## License

GPL-3.0-or-later (Blender extensions must be GPL-compatible).
