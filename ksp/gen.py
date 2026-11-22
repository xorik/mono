#!/usr/bin/env python3
"""gen.py - writes build.ninja for mono-2.0-bdwgc.dll (Windows x64) using clang-cl + lld-link + an xwin MSVC CRT/SDK splat.
Mirrors msvc/libmono-dynamic.vcxproj Release|x64 with MONO_TARGET_GC=bdwgc (sources from the msvc/*.targets files,
defines from mono.props). Called by build-windows-on-macos.sh; see ksp/README.md."""
import os, re, sys, subprocess, argparse, xml.etree.ElementTree as ET
ap = argparse.ArgumentParser()
ap.add_argument('--src', required=True, help='repository root (holds mono/, msvc/, external/bdwgc/)')
ap.add_argument('--out', required=True, help='build directory')
ap.add_argument('--xwin', required=True, help='xwin splat output (holds crt/ and sdk/)')
ap.add_argument('--clang-cl', default='clang-cl')
ap.add_argument('--llvm-ml64', default='llvm-ml64')
ap.add_argument('--lld-link', default='lld-link')
ap.add_argument('--extra-cflags', default='')
ap.add_argument('--gc-cflags', default='')
ap.add_argument('--opt', default='/O2')
a = ap.parse_args()
SRC = os.path.abspath(a.src); MSVC = SRC + '/msvc'; OUT = os.path.abspath(a.out); XW = os.path.abspath(a.xwin)
NS = '{http://schemas.microsoft.com/developer/msbuild/2003}'
PROPS = {'Platform': 'x64', 'Configuration': 'Release', 'MONO_TARGET_GC': 'bdwgc', 'MonoSourceLocation': SRC,
         'MSBuildThisFileDirectory': MSVC + '/'}

def expand(s):
    return re.sub(r'\$\((\w+)\)', lambda m: PROPS.get(m.group(1), ''), s or '')

def cond(c):
    if not c: return True
    c = expand(c)
    for p in re.split(r'\s+(?:And|and)\s+', c):
        m = re.fullmatch(r"\s*'([^']*)'\s*(==|!=)\s*'([^']*)'\s*", p)
        if not m: raise SystemExit('unsupported condition: ' + c)
        if (m.group(1) == m.group(3)) != (m.group(2) == '=='): return False
    return True

srcs = []; asms = []
def load(path):
    root = ET.parse(path).getroot()
    for el in root:
        tag = el.tag.replace(NS, '')
        if tag == 'Import':
            p = expand(el.get('Project'))
            if os.path.exists(p) and p.endswith('.targets'): load(p)
        elif tag == 'PropertyGroup' and cond(el.get('Condition')):
            for pr in el:
                if cond(pr.get('Condition')): PROPS[pr.tag.replace(NS, '')] = expand(pr.text)
        elif tag == 'ItemGroup' and cond(el.get('Condition')):
            for it in el:
                t = it.tag.replace(NS, '')
                if t not in ('ClCompile', 'MASM') or not cond(it.get('Condition')): continue
                if any(expand(x.text).strip().lower() == 'true' for x in it if x.tag.replace(NS, '') == 'ExcludedFromBuild'): continue
                f = expand(it.get('Include')).replace('\\', '/')
                (srcs if t == 'ClCompile' else asms).append(os.path.normpath(f))

for t in ['eglib.targets', 'libmonoutils.targets', 'libmonoruntime.targets', 'libmini.targets', 'libgcmonosgen.targets']:
    load(MSVC + '/' + t)
srcs.append(SRC + '/mono/mini/mini-windows-dllmain.c')
srcs = list(dict.fromkeys(srcs))
missing = [s for s in srcs if not os.path.exists(s)]
if missing: raise SystemExit('missing sources: %s' % missing)

# generated headers (what the Visual Studio build generates)
GEN = OUT + '/gen'; os.makedirs(GEN + '/mini', exist_ok=True)
ac = open(SRC + '/configure.ac').read()
ver = re.search(r'AC_INIT\(mono, \[(.*?)\]', ac).group(1)
ctr = int(re.search(r'MONO_CORLIB_COUNTER=(\d+)', ac).group(1))
v = [int(x) for x in ver.split('.')]
cfg = open(SRC + '/winconfig.h').read().replace('#MONO_VERSION#', ver).replace(
    '#MONO_CORLIB_VERSION#', '1%02d%02d%02d%03d' % (v[0], v[1], 0, ctr))
def wr(p, s):
    if not os.path.exists(p) or open(p).read() != s: open(p, 'w').write(s)
wr(GEN + '/config.h', cfg)
wr(GEN + '/version.h', '#define FULL_VERSION "Visual Studio built mono"\n')
wr(GEN + '/eglib-config.h', open(SRC + '/mono/eglib/eglib-config.hw').read())
subprocess.check_call([sys.executable, SRC + '/mono/mini/genmdesc.py', 'TARGET_AMD64', SRC + '/mono/mini',
                       GEN + '/cpu-amd64.h', 'amd64_desc', SRC + '/mono/mini/cpu-amd64.md'])

SYS = ['/imsvc' + XW + '/crt/include'] + ['/imsvc' + XW + '/sdk/include/' + d for d in ('ucrt', 'um', 'shared', 'winrt')]
COMMON = ['--target=x86_64-pc-windows-msvc', '/c', '/nologo', '/MT', '/Oi', '/GF', '/Z7', '/W0', '-fms-compatibility-version=19.00',
          '/Brepro', '-Wno-error', '-Wno-incompatible-pointer-types', '-Wno-int-conversion',
          '-Wno-implicit-function-declaration', '-Wno-incompatible-function-pointer-types']
MDEFS = ('__default_codegen__ _CRT_SECURE_NO_WARNINGS _CRT_NONSTDC_NO_DEPRECATE HAVE_CONFIG_H GC_NOT_DLL WIN32_THREADS WINVER=0x0600 '
         '_WIN32_WINNT=0x0600 _WIN32_IE=0x0501 _UNICODE UNICODE FD_SETSIZE=1024 NVALGRIND WIN32 WIN32_LEAN_AND_MEAN MONO_DLL_EXPORT WIN64 NDEBUG').split()
GCDEFS = ['HAVE_BDWGC_GC', 'HAVE_BOEHM_GC']
BDW = SRC + '/external/bdwgc'
INC = [GEN, GEN + '/mini', SRC, SRC + '/mono', BDW + '/include', BDW + '/libatomic_ops/src', SRC + '/mono/eglib']
mono_cflags = COMMON + [a.opt] + ['/D' + d for d in MDEFS + GCDEFS] + ['/I' + i for i in INC] + SYS + a.extra_cflags.split()
GCD = ('WIN32_THREADS ALL_INTERIOR_POINTERS=1 GC_GCJ_SUPPORT=1 JAVA_FINALIZATION=1 NO_EXECUTE_PERMISSION=1 GC_NO_THREADS_DISCOVERY=1 '
       'IGNORE_DYNAMIC_LOADING=1 GC_DONT_REGISTER_MAIN_STATIC_DATA=1 GC_VERSION_MAJOR=7 GC_VERSION_MINOR=7 GC_VERSION_MICRO=0 GC_THREADS=1 '
       'USE_MMAP=1 USE_MUNMAP=1').split()
gc_cflags = COMMON + ['/O1'] + ['/D' + d for d in GCD + ['_CRT_SECURE_NO_WARNINGS', 'NDEBUG']] + ['/I' + BDW + '/include', '/I' + BDW + '/libatomic_ops/src'] + SYS + a.gc_cflags.split()

def q(l): return ' '.join(x.replace(' ', '$ ') for x in l)
n = ['ninja_required_version = 1.5', 'builddir = ' + OUT,
     'mcflags = ' + q(mono_cflags), 'gcflags = ' + q(gc_cflags),
     'rule cc\n  command = %s $flags /Fo$out $in\n  description = CC $in' % a.clang_cl,
     'rule ml\n  command = %s -m64 /nologo /c /DX64 /Fo$out $in\n  description = ML $in' % a.llvm_ml64,
     'rule link\n  command = %s /nologo /dll /machine:x64 /debug:full /pdb:$pdb /out:$out $def /libpath:%s/crt/lib/x86_64 '
     '/libpath:%s/sdk/lib/um/x86_64 /libpath:%s/sdk/lib/ucrt/x86_64 /opt:ref /opt:icf /Brepro /ignore:4099 $in $libs\n  description = LINK $out'
     % (a.lld_link, XW, XW, XW)]
objs = []
for s in srcs:
    o = OUT + '/obj/' + os.path.relpath(s, SRC).replace('/', '_').rsplit('.', 1)[0] + '.obj'; objs.append(o)
    n.append('build %s: cc %s\n  flags = $mcflags' % (o, s))
for s in asms:
    o = OUT + '/obj/' + os.path.basename(s) + '.obj'; objs.append(o)
    n.append('build %s: ml %s' % (o, s))
o = OUT + '/obj/bdwgc_gc.obj'; objs.append(o)
n.append('build %s: cc %s\n  flags = $gcflags' % (o, BDW + '/extra/gc.c'))
DLL = OUT + '/mono-2.0-bdwgc.dll'
libs = 'mswsock.lib ws2_32.lib ole32.lib oleaut32.lib psapi.lib version.lib advapi32.lib winmm.lib kernel32.lib user32.lib shell32.lib'
n.append('build %s: link %s\n  pdb = %s\n  def = /def:%s\n  libs = %s' % (DLL, ' '.join(objs), DLL[:-4] + '.pdb', MSVC + '/libmono-dynamic.def', libs))
os.makedirs(OUT + '/obj', exist_ok=True)
wr(OUT + '/build.ninja', '\n'.join(n) + '\n')
print('sources', len(srcs), 'asm', len(asms), '->', OUT + '/build.ninja')
