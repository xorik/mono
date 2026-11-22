# Mono runtime for KSP 1.12.5 with GC memory fixes

This branch (`ksp-1.12.5`) rebuilds `<KSP>/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll` for Kerbal Space Program 1.12.5
(Unity 2019.4.18f1) from Unity's Mono fork at `1ffd4e7bb6` (tag `2019.4.18f1`, branch `unity-2019.4-mbe`) plus two small sets of
Boehm GC changes.

## What changes

KSP with many mods keeps far more memory than it uses, mainly because the conservative Boehm GC mistakes integers and hashes for
pointers into its heap. The release build turns on two settings: the GC heap is reserved at high addresses (`MEM_TOP_DOWN`), so ordinary
numbers no longer look like heap pointers, and arrays of structs that contain references are scanned exactly, element by element,
instead of conservatively. Everything else in the runtime is unchanged: the DLL is ABI-identical to the one KSP ships (all 275 functions
UnityPlayer imports, with identical signatures, and 1544 identical struct layouts); it only adds four exports (`mono_ksp_gc_*`).
Measured on a long play route with a large mod set: process footprint 0.7 to 1.4 GB lower, Mono heap at the end 1.42 vs 2.35 GB,
full-GC pauses 29 vs 35 s (GC pauses do not get longer).

Commits on top of upstream:
1. `external/bdwgc`: the submodule replaced by the unchanged Unity bdwgc tree (`f19e5f4`) with its `libatomic_ops` (`4672227`).
2. bdwgc: top-down heap placement, precise struct-array marking, unmap threshold variable and unmap helpers, two optional sweep knobs.
3. mono (`mono/metadata/boehm-gc.c`): the environment switches, `KSP_RELEASE_DEFAULTS`, the `mono_ksp_gc_*` exports and the
   `ksp-mono-gc.txt` settings file.
4. This folder (build script and README).

## Build (macOS)

```
brew install llvm lld ninja xwin          # release build: llvm/lld 23.1.4, ninja 1.13.2, xwin 0.10.0
ksp/build-windows-on-macos.sh             # -> build-win64/mono-2.0-bdwgc.dll (+ .pdb), about 2 minutes
```
xwin downloads the MSVC CRT and Windows SDK from Microsoft (release build: CRT 14.44.35220, SDK 10.0.26100; you accept Microsoft's
license). The script compiles the same sources and flags as Unity's `msvc/libmono-dynamic.vcxproj` (Release|x64, Boehm GC) with
`clang-cl`, plus `/DKSP_RELEASE_DEFAULTS=1`. A rebuild is not byte-identical to our release DLL: absolute source paths end up in assert messages
and in the PDB.

Only the parts of Unity's repository needed for this DLL are part of the build (`mono/`, `msvc/`, `external/bdwgc`); the class libraries
(`mcs/`) and the other submodules are not used.

## Install / roll back

Quit KSP first. In `<KSP>/MonoBleedingEdge/EmbedRuntime/`:
1. Back up the original `mono-2.0-bdwgc.dll` (KSP 1.12.5 ships md5 `d3e7274925adb2ef09a8e90a78e9fd49`), e.g. as `mono-2.0-bdwgc.dll.orig`.
2. Copy the new `mono-2.0-bdwgc.dll` there.

Roll back: copy the backup over it again, or on Steam use "Verify integrity of game files".

Check it is active: after one start, `ksp-mono-gc.txt` next to the DLL contains `KSP mono GC: ... precise_arrays=2 ... top_down=1 ...`.

Turn a setting off without uninstalling: set the environment variable `MONO_KSP_GC_TOP_DOWN=0` and/or `MONO_KSP_GC_PRECISE_ARRAYS=0`
for the game process. Other switches (not used by the release defaults; see the comment in `mono/metadata/boehm-gc.c`): `MONO_KSP_GC_HEAP_INTERIOR=0`,
`MONO_KSP_GC_LONG_DESCR=1`, `MONO_KSP_GC_RECLAIM_FULLEST=1`, `MONO_KSP_GC_NO_GROW_GC=1`, `GC_UNMAP_THRESHOLD=n`.

## License

Same as upstream; all upstream license files are unchanged. The Mono runtime (`mono/`) is MIT-licensed (see `LICENSE`, `PATENTS.TXT`);
bdwgc and libatomic_ops are under their own licenses (`external/bdwgc/README.md`, section "Copyright & Warranty"; `external/bdwgc/libatomic_ops/COPYING`).
Our changes are released under the same licenses as the files they modify.
