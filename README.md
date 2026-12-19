# Adarsh Singh: interactive 3D waterfall

A full-screen WebGL scene. A tiered waterfall sits on the right, and the name "Adarsh Singh" is on the left. A rigged human drops in at the top of the falls and slides down the water. He launches off a rock, rolls in the air and curls into a ball, which settles as the dot on the "i" in Singh. The water keeps flowing after he lands.

All models, materials, the rig and the animation are built in Blender from Python scripts. The website uses React, Vite, TypeScript, Three.js, React Three Fiber and Drei.

## Run it

```
npm install
npm run dev
```

Open http://localhost:5173. The built assets are already in `public/`, so Blender is not needed just to run the site.

Controls (bottom left): **Replay**, **Pause / Resume**, **Sound** (synthesised water and impact sounds, off by default) and **Cinematic** (slow camera drift). Moving the mouse adds subtle parallax.

## Deploy

Live at https://adarsh-waterfall.adarsh-waterfall.workers.dev

The site is static, so it is served by Cloudflare as Workers static assets (the successor to Cloudflare Pages). `wrangler.jsonc` points it at the Vite build in `dist/`; no Worker code runs. On the free plan:
- requests for static files are unlimited;
- each file can be up to 25 MB (the largest here, `environment.glb`, is 17 MB).

Log in once with `npx wrangler login`, then:

```
npm run deploy
```

This builds into `dist/` and uploads it as a new production version.

## Rebuild the 3D assets (optional)

You need Blender 5.3 (`winget install BlenderFoundation.Blender`). The character stage also needs the MPFB extension:

```
blender --online-mode --command extension install mpfb --sync --enable
```

It also needs the MakeHuman system assets pack (CC0, link in `blender/assets/CREDITS-character.md`), unpacked so that `blender/assets/mpfb/system_assets/` holds its `skins`, `hair`, `clothes` and other folders.

Then:

```
npm run blender                       # all stages, no preview renders
powershell -File blender/tools/build_all.ps1 -Render -Impostors   # also preview PNGs and tree impostors
```

On the first run, `blender/tools/fetch_assets.ps1` downloads the CC0 source scans, textures, HDRI and font. The stages are:

| Stage | Script | Output |
|---|---|---|
| 0 | `00_impostors.py` | Renders the Poly Haven tree scans (0.3 to 1.5 M triangles each, 2k textures) into front-view cards at 1536 to 2048 px: an albedo pass with the canopy's ambient occlusion baked in and a normal-map pass, in `blender/build/impostors/` |
| 1 | `01_environment.py` | Procedural layered cliffs (`terrain.py`), placed rock scans, ferns, the canopy cards, every water sheet, the character path and `scene.json` |
| 2 | `02_typography.py` | The extruded, bevelled name. The i dot is a separate object, and the glyph boxes are stored for the flight solver |
| 3 | `03_character.py` | The human (MakeHuman CC0 assets through MPFB: warm brown skin, textured short crop, relaxed hands baked from MakeHuman's finger bones), rig, skin weights, five actions, and the master file `blender/build/adarsh_waterfall.blend`. `-- --hair short04` tries another hairstyle |
| 4 | `04_landscape.py` | The valley around the falls: lake bed, shores, meadow and forest hills, two distant ranges, and about 740 tree cards, in `public/models/landscape.glb` |
| 5 | `05_birds.py` | A herring-type gull and a barn swallow (under 2k triangles each, vertex-colour plumage, with span and chord data for the wing shader), in `public/models/birds.glb` |

`blender/scripts/layout.py` holds the shared numbers: lip positions, basin height, kicker, text placement and camera. Every stage reads it, so the rocks, the water, the path and the name always line up.

## How it works

**Water.**
- Each fall is a ribbon built along its real projectile curve. The shader in `src/shaders/waterfall.*` advects streaks with the flow time of a falling particle, `tau = (sqrt(v0^2 + 2 g s) - v0) / g`, so the water visibly speeds up as it drops. It also adds aeration lower down, ragged edges and a dissolving foot.
- Pools use a transmissive physical material (IOR 1.333) with two drifting normal maps.
- Foam, impact splashes (GPU particles), spray from the character's wake, and two mist layers run on their own clock. They never stop or reset.
- The falls drain into a lake: three.js's `Water` object, a real planar mirror with Fresnel reflectance, drifting ripples and sun glints. It reflects the cliffs, falls, trees, sky and name. A shadow on it only dims the light scattered up from below the surface, and the sun's glints vanish in the shade.
- The water flows all the way down. The upper fall feeds the river, then the main falls, then the basin. The basin overflows in two directions:
  - through a gap in its rim, it drops onto a ledge and then into the lake (`Fall_Cascade_0` and `Fall_Cascade_1`);
  - to the left, the stream carries the character to the kicker and spills into the lake beside it.

**Rock base.** `build_rock_base()` in `01_environment.py` builds the solid rock that carries the basin rim, the stream and the kicker above the lake.
- It is shaped from below on a 15 cm grid of upward rays:
  - it rises a little into the foot of every rock;
  - it stays just under the stream water, with low banks on both sides;
  - it fills up to the shelf's overhang.
- It drops into the lake at a steep slope, broken into the cliff's horizontal strata.
- It stays clear of every falling sheet and of the water where the sheets land.
- Its material is the cliff's own, warmed a little and with half the moss (it has more ledges facing up), so both read as one rock.

**Surroundings.**
- `Sky.tsx`: a daylight dome with a blue gradient and a sun glow. Heaped cumulus sit along the horizon (modelled in azimuth/elevation space so they keep their height), with a thin layer higher up. Both are lit by a short march towards the sun.
- `Landscape.tsx`: the valley from stage 4. Tree cards share one shader (`src/lib/treeCards.ts`). They are lit in 3D through their baked normal maps and use alpha-to-coverage for soft leaf edges. Alpha is scaled with the mip level, so distant crowns keep their density.
- `Birds.tsx`: gulls and barn swallows modelled in stage 5. The articulated wing beat runs in the vertex shader: the arm swings from the shoulder, the hand lags from the wrist, and the wing folds on the upstroke. The birds alternate flapping and gliding at their real beat rates, and bank into the turns of looping, deterministic flight paths.
- `src/lib/heightFog.ts`: aerial haze measured per pixel. It leaves the falls and the near shore crisp and fades the distant ranges to blue-grey.

**Motion.** `src/lib/trajectory.ts` computes the whole journey once, deterministically:
- **Slide:** integrated along the path with gravity, friction (`a = g sin(theta) - mu g cos(theta) - drag v|v| + k (v_current - v)`) and drag towards the water's speed. Inside a falling sheet the body falls freely. Plunging into the river costs speed.
- **Take-off:** a 0.14 s push with constant acceleration from the chute velocity to the launch velocity, so position and velocity stay continuous. The push has to stay within 38 degrees of the rock's normal.
- **Flight:** a ballistic arc solved to end exactly on the dot's centre. It is checked against every letter it passes over, using the body's extent as it tucks and shrinks.
- **Spin:** angular momentum is conserved. The spin speeds up as the body curls (smaller moment of inertia).
- **Wet look:** from the moment he drops into the falls, his clothes darken and turn glossy, his hair slicks and his skin takes a wet sheen. Shaded skin keeps a little warm light, as if scattered under the skin.
- **Entry:** the drop at the top uses a looping free-fall pose: knees bent, legs apart and pedalling slightly, arms out for balance.
- **Morph:** the character curls up with the Tuck action. A vertex-shader morph, applied after skinning, then pulls every vertex onto a sphere around the body's centre, and the ball shrinks onto the dot. It is the same skinned mesh the whole way; no sphere is swapped in.

**One master clock.** `AnimationController.tsx` drives the character, the camera events and the sounds from one clock. The water has its own clock, so replay never disturbs it.

**Responsive framing.** `src/lib/layout.ts` adapts the layout to the screen shape:
- **wide** (16:9 and wider): name left, waterfall right.
- **medium:** the name is a little smaller.
- **stacked** (portrait): the waterfall is on top and the name is below.

The camera distance is solved so the falls, the name and the whole flight arc fit the frame. The landing target moves with the name.

**Image quality.**
- Rock scans, cliffs, ground and moss use Poly Haven's 2k texture sets, with 16x anisotropic filtering. The HDRI is 2k.
- The renderer takes 4x MSAA, 4096 shadow maps and a 1536 px lake reflection. `AdaptiveResolution.tsx` raises the render resolution to up to 1.6x the screen's while the frame rate has headroom, and lowers it again if not. `?ss=0..1` pins it for testing.

**Performance.**
- Draco-compressed environment geometry and WebP textures.
- The forest is image cards, and the water is shaders rather than simulation.
- Particle counts are capped.
- A low preset (fewer particles, no shadows, no post-processing, lower resolution) is picked automatically on mobile and weak GPUs. Force it with `?quality=low`.

## Checking it

`npm run verify` (with the dev server running) opens the site in headless Chrome or Edge at five screen sizes. It does the following:
- records load time and frame rate;
- captures each phase of the story to `verify-out/`;
- measures how far the final dot is from the i's dot position (`dotError`, in metres; it reads 0.00000 when aligned).

`node tools/probe.mjs --from touchdown --to land` takes close-ups with a camera that follows the character.

Debug URL flags: `?t=7.5` starts at a time, `&freeze` pauses, `&ui=0` hides the controls, `&nofx` turns off post-processing, `&follow` turns on the follow camera.

## Design decisions

- **No Rapier.** The landing must hit the dot exactly every time. A rigid-body engine would make it depend on frame timing, so the physics is computed analytically and replays identically.
- **No Mantaflow.** A baked fluid cache would be large and would loop visibly. Shader water flows forever at almost no cost.
- **No KTX2 textures.** WebP and JPEG inside the GLBs are used instead. The download is about 40 MB with the 2k sets, which loads quickly from localhost. KTX2/Basis would be the next step before hosting it publicly.

## Credits

- Rock and plant scans, rock textures and the HDRI: [Poly Haven](https://polyhaven.com), CC0.
- Human base mesh, skin, hair, clothes and shoes: MakeHuman system assets and MPFB 2, CC0 (see `blender/assets/CREDITS-character.md`).
- Font: Playfair Display, SIL Open Font License.
