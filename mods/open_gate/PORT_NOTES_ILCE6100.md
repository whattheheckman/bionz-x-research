# Port notes: Open Gate 3:2 (`mods/open_gate`) → ILCE-6100 FW 1.00

**Status: in progress, not buildable for this body yet.** All 98 address sites are located on the
target: 95 with stock bytes equal to the source, and the three runtime `rt_t14` rows through their boot
caller's GOT loads (section 3). `--target ilce_6100` builds, and the Unicorn real-firmware case passes
against this body's own `av-cam.bin` and `libmpr.so` (section 3). No QEMU run yet. Nothing here has run on
a camera.

## 1. Identity

| | Source build | Target build |
| :--- | :--- | :--- |
| Model / firmware | ILCE-6400A 1.01 (`--target ilce_6400a`; updater files equal the camera's, E0679) | ILCE-6100 FW 1.00, one physical body (model code `0032851510`), E9108 |
| `TargetProfile` | `src/a6400/targets/bodies/ilce_6400a.py` | `src/a6400/targets/bodies/ilce_6100.py` (note: sourced from the ILCE-6100A 1.01 updater, not from this build) |
| `av-cam.bin` | 16,822,380 B, `3029a174b393fee9b2624d27737c20bc60e71cbbb33736b2a9363b57184ee03d` (`Update_ILCE6400AV101.exe`) | `/system/av-cam.bin`, 16,674,456 B, `865f104d4f0e88830e29eae75874d635573694ca096f5616bb9e69858010bc54` |
| `libmpr.so` | `dfca46967875926b4397af929981dd66daeb242c97b8a7e92f44a456f8432807` (same updater) | `/usr/lib/libmpr.so`, 12,740,320 B, `fed70e6c7c81fdbeea3dbb3dee9329acf17a129d860e8e12f716317678027711` |
| `ORIL` header data VA / size (`+0xB8` / `+0xBC`, guarded by the mod) | `0x644F5B80` / `0x000D079C` | `0x644D3380` / `0x000CEE64` |

The target files were pulled read-only from the camera over Senser (E9108). They differ from the
ILCE-6100 FW 1.00 dump used in E9101-E9105 (that dump's `av-cam.bin` is `58b2118d...`, 16,803,048 B),
so this port is pinned to the hashes above, not to "ILCE-6100 1.00" in general. The mod must refuse to
run when the `ORIL` header or any guarded site does not match.

## 2. Every changed site

Generated from `artifacts/analysis/open-gate-a6100-site-map-3/site_map.json` (mapper run 3) plus four
manual resolutions, reading the target's bytes from the pulled files. "Stock bytes on target" are the
first four bytes at the site; `= source` means they equal the source build's bytes at the source site,
which is what the mod's per-site guards check. The new values come from the mod's own site tables in
`open_gate.c` (column "Patched by"); the tables keep their per-site offsets from these bases.

Address forms: `av-cam.bin` sites are physical addresses of the `ORIL` image (PA = file offset +
`0x035C6000`); `MPR_*` sites are `libmpr.so` file offsets (the mod adds the runtime library base).

Methods:

- `site mapper, exact`: `python -m tools.research.open_gate_site_map` found the stock bytes around the site
  exactly once; the window size is given.
- `site mapper, pointer_masked`: no exact window matched because the table embeds link-time pointers; the
  mapper wildcarded aligned pointer words in the image's own address range and still found exactly one
  match. The five register-list sites were also checked by hand: all 13 rows of the block (pointer fields
  masked) match once, every row pointer moved by the same `-0x240F8`, and the 13 register descriptors they
  point to have identical first 16 bytes.
- `disassembly` / `spacing`: manual resolutions described in the row.

Shift summary (target minus source): VENC tables `-0x14F30` (42 sites), timing/size tables `-0x14D38`,
FE6/FE9/rcv_desc `-0x14F18`, register list `-0x23BA8`, `libmpr.so` profile tables `+0x11868`/`+0x11870`,
`EncOpen` immediates `+0xF044`; code sites move by several different amounts. No constant offset is used.

| Site | Source address | Target address | Stock bytes on target | Patched by | How the target address was found |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `PA_SEL24_4K` | `0x0390C184` | `0x038FB23C` | `1f20f8bd` (= source) | SENSOR_4K/HD_SITES | site mapper, exact, 16-byte window |
| `PA_SEL24_HD` | `0x0390C1AC` | `0x038FB264` | `0720f8bd` (= source) | SENSOR_4K/HD_SITES | disassembly: same mode-select function, same `cmp`/`beq` chain, +0x28 from the mapped 4K site |
| `PA_SEL25_4K` | `0x0390C28A` | `0x038FB342` | `8920f8bd` (= source) | SENSOR_4K/HD_SITES | site mapper, exact, 16-byte window |
| `PA_SEL25_HD` | `0x0390C2DE` | `0x038FB396` | `0520f8bd` (= source) | SENSOR_4K/HD_SITES | disassembly: same function, +0x54 from the mapped 4K site; neighbouring `bl` displacements differ |
| `PA_SEL30_4K` | `0x03D5087A` | `0x03D3C23C` | `132038bd` (= source) | SENSOR_4K/HD_SITES | site mapper, exact, 16-byte window |
| `PA_SEL30_HD` | `0x03D5088E` | `0x03D3C250` | `052038bd` (= source) | SENSOR_4K/HD_SITES | site mapper, exact, 16-byte window |
| `PA_EXL_MAIN` | `0x037702E2` | `0x0375F516` | `056f88bf` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_EXL_SUB` | `0x03CE501E` | `0x03CD0A5C` | `196fd3f8` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_BUF_BNE` | `0x03CB445A` | `0x03C9D2A0` | `12d108e0` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_T10_NTSC` | `0x03E282AC` | `0x03E13574` | `94020000` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_T10_PAL` | `0x03E28474` | `0x03E1373C` | `94020000` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_RT_T14_M10` | `0x042062FC` | `0x041E4FA0` | runtime `.bss` (zero in the file; checked at run time by `valid_t10_hv`) | rt_t14 writes | GOT loads of the boot caller (section 3); `rt_t14` base `0x641E4AF0` + row x `0x78` |
| `PA_REGLIST_R1_AL` | `0x04550F6E` | `0x0452D3C6` | `41414000` (= source) | REGLIST sites | site mapper, pointer_masked, 20-byte window, 1 masked word(s) |
| `PA_REGLIST_R10_AL` | `0x04551022` | `0x0452D47A` | `8a566a00` (= source) | REGLIST sites | site mapper, pointer_masked, 20-byte window, 1 masked word(s) |
| `PA_REGLIST_R11_AL` | `0x04551036` | `0x0452D48E` | `02010000` (= source) | REGLIST sites | site mapper, pointer_masked, 20-byte window, 1 masked word(s) |
| `PA_REGLIST_R12_AL` | `0x0455104A` | `0x0452D4A2` | `dc446c00` (= source) | REGLIST sites | site mapper, pointer_masked, 20-byte window, 1 masked word(s) |
| `PA_REGLIST_R13_AL` | `0x0455105E` | `0x0452D4B6` | `0a0d0400` (= source) | REGLIST sites | site mapper, pointer_masked, 20-byte window, 1 masked word(s) |
| `PA_FE6_BASE` | `0x03E17A24` | `0x03E02B0C` | `a00c720d` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_FE9_BASE` | `0x03E189E4` | `0x03E03ACC` | `a00c720d` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_M16_VACT` | `0x03E27E1C` | `0x03E130E4` | `300d0000` (= source) | see `open_gate.c` | site mapper, exact, 48-byte window |
| `PA_M17_VACT` | `0x03E27E68` | `0x03E13130` | `300d0000` (= source) | see `open_gate.c` | site mapper, exact, 48-byte window |
| `PA_RCV_BASE` | `0x03E1C2D0` | `0x03E073B8` | `00000000` (= source) | see `open_gate.c` | site mapper, exact, 48-byte window |
| `PA_T16_NTSC` | `0x03E2833C` | `0x03E13604` | `5e030000` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_T17_NTSC` | `0x03E28354` | `0x03E1361C` | `3b030000` (= source) | see `open_gate.c` | site mapper, exact, 64-byte window |
| `PA_T16_PAL` | `0x03E28504` | `0x03E137CC` | `5e030000` (= source) | see `open_gate.c` | site mapper, exact, 16-byte window |
| `PA_T17_PAL` | `0x03E2851C` | `0x03E137E4` | `3b030000` (= source) | see `open_gate.c` | site mapper, exact, 64-byte window |
| `PA_RT_T14_M16` | `0x042065CC` | `0x041E5270` | runtime `.bss` (zero in the file; checked at run time by `valid_t10_hv`) | rt_t14 writes | GOT loads of the boot caller (section 3); `rt_t14` base `0x641E4AF0` + row x `0x78` |
| `PA_RT_T14_M17` | `0x04206644` | `0x041E52E8` | runtime `.bss` (zero in the file; checked at run time by `valid_t10_hv`) | rt_t14 writes | GOT loads of the boot caller (section 3); `rt_t14` base `0x641E4AF0` + row x `0x78` |
| `PA_SELE_CRASH` | `0x03909BA8` | `0x038F8C68` | `3f603368` (= source) | SENSOR_4K/HD_SITES | site mapper, exact, 16-byte window |
| `PA_DMM_0` | `0x03DF4584` | `0x03DDF614` | `80020000` (= source) | AVCAM_4K/HD_U32_SITES | site mapper, exact, 16-byte window |
| `PA_DMM_1` | `0x03DF462C` | `0x03DDF6BC` | `80020000` (= source) | AVCAM_4K/HD_U32_SITES | spacing: DMM_0 + 0xA8; 0xA8-byte block byte-identical (three identical blocks side by side) |
| `PA_DMM_2` | `0x03DF46D4` | `0x03DDF764` | `80020000` (= source) | AVCAM_4K/HD_U32_SITES | spacing: DMM_0 + 0x150; 0xA8-byte block byte-identical |
| `PA_VPI_0` | `0x03DF4B3C` | `0x03DDFB38` | `000f0000` (= source) | AVCAM_4K/HD_U32_SITES | site mapper, exact, 16-byte window |
| `PA_VPI_1` | `0x04548678` | `0x045247AC` | `000f0000` (= source) | AVCAM_4K/HD_U32_SITES | site mapper, pointer_masked, 16-byte window, 1 masked word(s) |
| `PA_VPI_2` | `0x045747A8` | `0x045510B8` | `000f0000` (= source) | AVCAM_4K/HD_U32_SITES | site mapper, pointer_masked, 24-byte window, 3 masked word(s) |
| `MPR_ENCOPEN_HD_OFF` | `0x00870696` | `0x0087F6DA` | `4ff4f063` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_ENCOPEN_4K_OFF` | `0x008706A2` | `0x0087F6E6` | `4ff47063` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `VENC_4K_PAS[0]` | `0x03E3959C` | `0x03E2466C` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 16-byte window |
| `VENC_4K_PAS[1]` | `0x03E395FC` | `0x03E246CC` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 16-byte window |
| `VENC_4K_PAS[2]` | `0x03E3977C` | `0x03E2484C` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_4K_PAS[3]` | `0x03E397E0` | `0x03E248B0` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[4]` | `0x03E39844` | `0x03E24914` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_4K_PAS[5]` | `0x03E398A8` | `0x03E24978` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[6]` | `0x03E3990C` | `0x03E249DC` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[7]` | `0x03E39970` | `0x03E24A40` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[8]` | `0x03E3A5F0` | `0x03E256C0` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 16-byte window |
| `VENC_4K_PAS[9]` | `0x03E3A654` | `0x03E25724` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_4K_PAS[10]` | `0x03E3A6B8` | `0x03E25788` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[11]` | `0x03E3A71C` | `0x03E257EC` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[12]` | `0x03E3A780` | `0x03E25850` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_4K_PAS[13]` | `0x03E3A7E4` | `0x03E258B4` | `000f7008` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[0]` | `0x03E3965C` | `0x03E2472C` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[1]` | `0x03E396BC` | `0x03E2478C` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[2]` | `0x03E399D4` | `0x03E24AA4` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[3]` | `0x03E39A38` | `0x03E24B08` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[4]` | `0x03E39A9C` | `0x03E24B6C` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[5]` | `0x03E39B00` | `0x03E24BD0` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[6]` | `0x03E39B64` | `0x03E24C34` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[7]` | `0x03E39BC8` | `0x03E24C98` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[8]` | `0x03E39C2C` | `0x03E24CFC` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[9]` | `0x03E39C90` | `0x03E24D60` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[10]` | `0x03E39CF4` | `0x03E24DC4` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[11]` | `0x03E39D58` | `0x03E24E28` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[12]` | `0x03E39DBC` | `0x03E24E8C` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[13]` | `0x03E39E20` | `0x03E24EF0` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[14]` | `0x03E39E84` | `0x03E24F54` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[15]` | `0x03E39EE8` | `0x03E24FB8` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[16]` | `0x03E39F4C` | `0x03E2501C` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[17]` | `0x03E39FB0` | `0x03E25080` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[18]` | `0x03E3A014` | `0x03E250E4` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[19]` | `0x03E3A078` | `0x03E25148` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[20]` | `0x03E3A0DC` | `0x03E251AC` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[21]` | `0x03E3A140` | `0x03E25210` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 16-byte window |
| `VENC_HD_PAS[22]` | `0x03E3A1A4` | `0x03E25274` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[23]` | `0x03E3A208` | `0x03E252D8` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 48-byte window |
| `VENC_HD_PAS[24]` | `0x03E3A26C` | `0x03E2533C` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[25]` | `0x03E3A2D0` | `0x03E253A0` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 16-byte window |
| `VENC_HD_PAS[26]` | `0x03E3A334` | `0x03E25404` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 24-byte window |
| `VENC_HD_PAS[27]` | `0x03E3A848` | `0x03E25918` | `80073804` (= source) | VENC_4K/HD_PAS | site mapper, exact, 16-byte window |
| `MPR_4K_U32_OFFS[0]` | `0x00A2F3D4` | `0x00A40C3C` | `000f0000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U32_OFFS[1]` | `0x00A2F3E4` | `0x00A40C4C` | `000f0000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U32_OFFS[2]` | `0x00A2F3F4` | `0x00A40C5C` | `000f0000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U32_OFFS[3]` | `0x00A2F404` | `0x00A40C6C` | `000f0000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U32_OFFS[4]` | `0x00A2F414` | `0x00A40C7C` | `000f0000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U32_OFFS[5]` | `0x00A5A130` | `0x00A6B9A0` | `000f0000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U16_OFFS[0]` | `0x007C81E0` | `0x007D7450` | `000f7008` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U16_OFFS[1]` | `0x007C9A78` | `0x007D8CE8` | `000f7008` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_4K_U16_OFFS[2]` | `0x008EBE20` | `0x008FB0A8` | `000f7008` (= source) | MPR_* tables / EncOpen | site mapper, pointer_masked, 16-byte window, 1 masked word(s) |
| `MPR_4K_U16_OFFS[3]` | `0x00A5A37C` | `0x00A6BBEC` | `000f7008` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U32_OFFS[0]` | `0x00A2F4B4` | `0x00A40D1C` | `80070000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U32_OFFS[1]` | `0x00A2F4D4` | `0x00A40D3C` | `80070000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U32_OFFS[2]` | `0x00A2F4F4` | `0x00A40D5C` | `80070000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U32_OFFS[3]` | `0x00A2F504` | `0x00A40D6C` | `80070000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U32_OFFS[4]` | `0x00A2F514` | `0x00A40D7C` | `80070000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U32_OFFS[5]` | `0x00A5A094` | `0x00A6B904` | `80070000` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U16_OFFS[0]` | `0x007C9A74` | `0x007D8CE4` | `80073804` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |
| `MPR_HD_U16_OFFS[1]` | `0x008EBE1C` | `0x008FB0A4` | `80073804` (= source) | MPR_* tables / EncOpen | site mapper, pointer_masked, 24-byte window, 1 masked word(s) |
| `MPR_HD_U16_OFFS[2]` | `0x00A5A2BC` | `0x00A6BB2C` | `80073804` (= source) | MPR_* tables / EncOpen | site mapper, exact, 16-byte window |

Reproduce the mapper run (source = ILCE-6400A 1.01 updater files, target = the E9108 pull):

```powershell
.\.venv-debugger\Scripts\python.exe -m tools.research.open_gate_site_map `
  --src-avcam firmware/extracted_a6400a_v101/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin `
  --src-libmpr firmware/extracted_a6400a_v101/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/lib/libmpr.so `
  --target "a6100_fw100|<pull>/system__av-cam.bin|<pull>/usr__lib__libmpr.so" `
  --out artifacts/analysis/<new-dir>
```

`tools.research.signature_scanner` was not used: it resolves Mod Loader / touch / platform anchors, not
these per-mode data tables. not checked: a cross-body scanner run for these sites.

## 3. What was run offline

- **Site mapping:** as above. 91 sites by the mapper, 4 by hand, 3 through the boot caller's GOT loads.
- **Build:** `bash mods/open_gate/build_wsl.sh <new-dir> --target ilce_6100` (alias `a6100`) compiles
  `open_gate.c` with `-DTARGET_ILCE6100=1`. The `TARGET_ILCE6100` blocks in `open_gate.c` hold the 98
  addresses of section 2 plus the `ORIL` header values of section 1; they were generated from the mapper
  report, the manual resolutions and the GOT follow, refusing any constant left unmapped. First build
  (GCC 15.2.0, root-free toolchain): `OpenGate32.mod` 9,780 B
  `b5c346c64f12f2d19487a722d4bc63ba53f8dc36f797737cdc8a8c7ed4116cb2`, `OpenGateSensor.mod` 6,672 B
  `8b97a0bd16998e53e6738f2937cf66c0b01b203bcdd90db5868b33e3cc68824d`. Both pass the SMOD v2 header and
  submenu check of `mods/open_gate/test_mod_v2_unicorn.py`; each build contains only its own target's
  `ORIL`/`rt_t14`/register-list constants. The `ilce_6400` and `ilce_6400a` builds stay bit-identical to
  the shipped `.mod` files. The A6100 `.mod` files are not shipped.
- **Unicorn:** `tests/test_open_gate_32_mod.py::TestOpenGateRealFirmwareUnicorn::test_real_ilce_6100_100_firmware_e2e`
  passes. It loads this body's pulled `av-cam.bin` and `libmpr.so` (hash-checked), the newest local
  `--target ilce_6100` `OpenGate32.mod` (override with `A6100_OPEN_GATE_MOD`), and runs the mod together
  with Sony's own functions from this build: the 24p/25p/30p mode-select functions, the drive-key lookup,
  the stripe check, FE select, `ExlHelper`, the buffer select, the register-list apply and
  `MprLibCore::EncOpen`'s converter, then checks the patched results and a bit-for-bit restore on OFF.
  Two functions are intercepted by the harness rather than run (as in the ILCE-6400A case): the imager
  singleton returns a stand-in object, and `is_supported` is answered from this build's drive-key table. The
  test's extra firmware addresses (`COORDS_6100.va_*`, `mpr_res_conv_fn_off`) were found with the masked
  instruction pattern (one match each, and each shift equals the shift of a mapped site inside the same
  code), except `va_imager_singleton_fn` `0x6378D4B4` and `va_drive_key_lookup_fn` `0x63CDDF94`, which were
  found through the call graph of matched functions (19 and 2 agreeing call sites) and confirmed instruction
  by instruction. Assumption: `rt_t14` is seeded with the ILCE-6400A case's boot values, because this body's
  real ones exist only at run time.
  Negative control: the same case with the ILCE-6400A `OpenGate32.mod` fails (the mode-select functions
  keep the stock drive keys 7/5/5 for HD instead of `0x44`), so the pass depends on the ILCE-6100 build.
  Full suite run: 6 passed, 1 skipped (ILCE-6400 2.00 files not staged locally).
- **QEMU:** not run. `sony-a6100` needs raw partition images of this build, which do not exist (E9108).
  The public ILCE-6100A 1.01 updater boots on `sony-a6100` (E9107) but is a different build.
- **Tables the camera builds at run time:** the three `rt_t14` rows (`PA_RT_T14_M10/M16/M17`) live in
  `.bss` and are populated at boot; E0722 names the populator as `0x63cf0018` on ILCE-6400 2.00. In both
  the source and the target file the whole region is zero (part of a 0x4A126F-byte zero block that ends
  exactly at the `.data` start), so file content cannot locate it. E0722 (ILCE-6400 2.00) lists four
  boot-filled tables called from `0x6379D500`: `rt_t10` (stride `0x30`), `rt_t14` (`0x78`), `rt_t18`
  (`0x34`), `rt_t1c` (`0x12`); on the source build the `rt_t14` base is VA `0x64205E4C` (M10 - 10 x 0x78).
  Tried and failed on the target, all offline:
  1. Thumb-2 `MOVW`/`MOVT` pairs building an `rt_t14` address: none in the source code.
  2. Literal-pool words in the `rt_t14` range: all were ASCII text, not pointers.
  3. The one real reference found: source `.data` word at PA `0x045C63C8` holding `0x64205E4C`, inside a
     mixed address table (code, `.data` and `.bss` pointers). Matching its 17 neighbours by pointer
     difference: no target match. Matching only its six `.bss` neighbours: no target match, so the `.bss`
     layout around these variables differs between the builds.
  4. Code literals addressing that table word (or up to 0x40 below it): none, so code reaches it through a
     base register and index, which needs data-flow analysis.
  **Resolved with headless Ghidra 12.2** (raw import at `0x635C6000`, Thumb, aggressive instruction
  finder; `tools/research/ghidra/AvcamPre.java` and `XrefReport.java`; receipts in
  `artifacts/analysis/ghidra-rt-t14-1/`, inputs hashed before import). Of 12 references into the table
  area on the source, function `0x6379F334` loads all three table addresses. It is position-independent:
  `r5` = literal + PC is a GOT base, and each table address is `ldr r3, [r5, r3]` with a literal slot
  offset, which is why no literal held a table address. `python -m tools.research.open_gate_rt_table_follow`
  emulates those loads on the source (self-check: `rt_t14` slot `0x645C63C8` -> `0x64205E4C`, `rt_t18`
  `0x64206734`, `rt_t10` `0x64205ABC`), finds the same caller on the target with only `bl` displacements and
  PC-relative `ldr` offsets wildcarded (one match, `0x6378F4B4`), and repeats the emulation there:
  `rt_t14` `0x641E4AF0`, `rt_t18` `0x641E53D8`, `rt_t10` `0x641E4760`. All three moved by the same
  `-0x2135C` and keep the source's distances (`+0x390`, `+0x8E8`). Rows M10/M16/M17 use the source stride
  `0x78`; all three target rows are zero in the file and below the target `.data` start.
  Runtime values: the mod does not compare these rows with fixed bytes. It reads h/v at `+0x08/+0x0C` and
  `+0x68/+0x6C`, accepts all-zero (not yet populated) or pairs that pass `valid_t10_hv`, and otherwise
  fails closed. Whether this body's boot-time values pass is not checked (they come from the T10 tables,
  which map with equal bytes).

## 4. Differences from the source design

- **Build identity:** different link layout for every section; one shift per table group, none global.
- **Register list:** same 13-row values and register descriptors; the rows' leading pointers differ, which
  is why exact matching failed.
- **HD mode-select sites:** same instructions; the following `bl` displacements differ.
- **Sensor:** the register values for these 13 rows equal the ILCE-6400A's. Whether the A6100 sensor
  accepts the patched values (6K tier) is unknown, as it already is on the 6400 (E0721-E0728).
- **Loader:** Mod Loader v2's `a6100` target (`tools/native_camera/mlv2/build_wsl.sh`, E9103) was derived
  from the E9101 dump. Re-checked against this body in E9109: the hooks, PLT stubs and shim cave match; the
  rect slots and the `libObj.so` event items moved. Since E9110 the same `a6100` build chooses between the two
  builds at run time (guard rect-prefix fallback; core byte checks before the `libObj` calls) and refuses
  anything else. Offline tests only; not run on this body.

## 5. What is not checked

- `rt_t14`: that the row stride and per-mode index are unchanged (inferred from the unchanged table distances), and this body's boot-time values.
- Unicorn with this body's real `rt_t14` boot values (seeded with ILCE-6400A values instead); the Sensor-only build (`OpenGateSensor.mod`) in the real-firmware case.
- That each located site has the same meaning (beyond equal stock bytes and, for the register list,
  equal descriptors).
- Mod Loader v2 on this body in QEMU or on the camera (E9110 checks are host `ptrace` and Unicorn only).
- Any QEMU or camera run.

## 6. First physical run

Not run.
