#!/bin/bash
# Does Safari take our shaders? Compiles every WGSL text of the page with WebKit's own compiler on Linux and repeats the checks of createRenderPipeline. How and why: README.md beside this file.
#   tools/wgsl/webkit.sh [26.5] [--short] [--msl]     version of iOS / Safari (26.0 26.1 26.2 26.4 26.5 27.0 27.1 27.2), `main`, `all`, or a tag of WebKit
# WEBKIT_DIR: where sources and builds stay (150 MB per version). JOBS: compilers side by side while building (2)
set -euo pipefail
export STATUS=$(cd "$(dirname "$0")/../.." && pwd); DIR=${WEBKIT_DIR:-${TMPDIR:-/tmp}/webkit-wgsl}; JOBS=${JOBS:-2}; V=26.5; SHORT=; MSL=
for a in "$@"; do case $a in --short) SHORT=short;; --msl) MSL=1;; -h|--help) sed -n 2,4p "$0"; exit 0;; *) V=$a;; esac; done
if [ "$V" = all ]; then bad=0; for v in 27.2 27.0 26.5 26.2 26.0; do echo "=== $v"; "$0" $v --short || bad=1; done; exit $bad; fi
case $V in # tags of the builds for iOS; 26.3 has never been published
  26.0) T=WebKit-7622.1.22.10.11;; 26.1) T=WebKit-7622.2.11.10.8;; 26.2) T=WebKit-7623.1.14.10.9;; 26.4) T=WebKit-7624.1.16.10.6;; 26.5) T=WebKit-7624.2.5.10.6;;
  27.0) T=WebKit-7625.1.29.18.27;; 27.1) T=WebKit-7625.2.8.18.3;; 27.2) T=WebKit-7626.1.17.10.8;; *) T=$V;; esac # the line of iOS 27: numbers after the pattern of the year before
need=; for c in git cmake ninja clang++ ruby perl python3 gperf node; do command -v $c > /dev/null || need="$need $c"; done; [ -e /usr/include/unicode/uchar.h ] || need="$need libicu-dev"
[ -z "$need" ] || { echo "missing:$need  (apt-get install git cmake ninja-build clang ruby perl python3 gperf libicu-dev; node 22)"; exit 2; }
C=$DIR/checker W=$DIR/$T OUT=$DIR/out/$T; mkdir -p "$C" "$W" "$OUT"
put() { cat > "$C/$1.new"; if cmp -s "$C/$1.new" "$C/$1"; then rm "$C/$1.new"; else mv "$C/$1.new" "$C/$1"; fi; } # untouched files are not compiled again

# ---------------------------------------------------------------- sources: only WTF (WebKit's standard library) and WebGPU, one commit, files fetched when needed
if [ ! -e "$W/ready" ]; then
  echo "fetching $T"; rm -rf "$W"; mkdir -p "$W/src"; cd "$W/src"; git init -q .; git remote add origin https://github.com/WebKit/WebKit
  for k in "core.sparseCheckout true" "extensions.partialClone origin" "remote.origin.promisor true" "remote.origin.partialclonefilter tree:0"; do git config $k; done
  printf '%s\n' /CMakeLists.txt /Source/CMakeLists.txt /Source/cmake/ /Source/WTF/ /Source/bmalloc/CMakeLists.txt /Source/WebGPU/ /Tools/Scripts/webkitperl/FeatureList.pm /Tools/Scripts/hmaptool /Configurations/ > .git/info/sparse-checkout
  git fetch -q --depth 1 --filter=tree:0 origin "$([ "$T" = main ] && echo refs/heads/main || echo "refs/tags/$T")"; git -c advice.detachedHead=false checkout -q FETCH_HEAD
  # three changes: nothing else of WebKit is built; no allocator of its own; a number that the headers only define for Apple's systems
  printf 'add_subdirectory(WTF)\nadd_subdirectory(WebGPU)\nadd_subdirectory(${CHECKER_DIR} ${CMAKE_BINARY_DIR}/checker)\n' > Source/CMakeLists.txt
  sed -i 's/set(wgslc_FRAMEWORKS WTF bmalloc)/set(wgslc_FRAMEWORKS WTF)/; s/WebKit::JavaScriptCore/WebKit::WTF/' Source/WebGPU/WGSL/CMakeLists.txt
  if grep -q '^set(WTF_FRAMEWORKS bmalloc)$' Source/WTF/wtf/CMakeLists.txt; then echo /Source/bmalloc/ >> .git/info/sparse-checkout; git read-tree -mu HEAD; sed -i '1i add_subdirectory(bmalloc)' Source/CMakeLists.txt; fi # since iOS 27 WTF does not build without it
  grep -q 'define VM_TAG_FOR_STRUCTUREALLOCATOR_MEMORY -1' Source/WTF/wtf/VMTags.h || sed -i 's/^#define VM_TAG_FOR_ISOHEAP_MEMORY -1$/&\n#define VM_TAG_FOR_STRUCTUREALLOCATOR_MEMORY -1/' Source/WTF/wtf/VMTags.h
  touch "$W/ready"
fi

# ---------------------------------------------------------------- our driver around the compiler
put CMakeLists.txt << 'END_OF_FILE'
# our driver on WebKit's compiler: the same sources as wgslc without its main; since iOS 27 they are a library of their own
set(wgcheck_SOURCES ${CMAKE_CURRENT_LIST_DIR}/wgcheck.cpp)
if (TARGET WGSLCore)
    set(wgcheck_LIBRARIES WGSLCore)
else ()
    get_target_property(sources wgslc SOURCES)
    foreach (s ${sources})
        if (s MATCHES "\\.cpp$" AND NOT s MATCHES "wgslc\\.cpp$")
            list(APPEND wgcheck_SOURCES ${CMAKE_SOURCE_DIR}/Source/WebGPU/WGSL/${s})
        endif ()
    endforeach ()
endif ()
set(W ${CMAKE_SOURCE_DIR}/Source/WebGPU/WGSL)
set(wgcheck_FRAMEWORKS WTF)
set(wgcheck_PRIVATE_INCLUDE_DIRECTORIES ${CMAKE_BINARY_DIR} ${CMAKE_BINARY_DIR}/Source/WebGPU/WGSL ${W} ${W}/AST ${W}/Metal)
set(wgcheck_DEPENDENCIES wgsl-types)
WEBKIT_EXECUTABLE_DECLARE(wgcheck)
WEBKIT_EXECUTABLE(wgcheck)
END_OF_FILE
put wgcheck.cpp << 'END_OF_FILE'
// Runs WebKit's WGSL compiler the way Safari does: Device::createShaderModule (staticCheck), BindGroupLayout + ShaderModule::convertPipelineLayout, Pipeline.mm createLibrary (prepare, constants, generate).
// Input: a file of jobs, one per line, fields separated by tabs: name, file with the WGSL, entry point ('' = all of them), layout ('auto' or groups separated by '|', entries by ';', fields by ',').
//   entry: binding,visibility(1 vertex 2 fragment 4 compute),b,<uniform|storage|read>,<dynamic 0/1>,<minBindingSize>  |  ...,s,<filtering|non|comparison>  |  ...,t,<float|unfilterable|depth|sint|uint>,<1d|2d|2da|cube|cubea|3d>  |  ...,x,<write|read|rw>,<format>,<dim>
// Output: one line of JSON per job. A job that brings the compiler down (RELEASE_ASSERT) is reported as crash, the next ones go on in a new process.
#include "config.h"

#include "AST.h"
#include "ASTVisitor.h"
#include "CallGraph.h"
#include "Types.h"
#include "WGSL.h"
#include "WGSLShaderModule.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sys/resource.h>
#include <unistd.h>
#include <wtf/DataLog.h>
#include <wtf/MainThread.h>
#include <wtf/MonotonicTime.h>
#include <wtf/text/StringToIntegerConversion.h>

using namespace WGSL;

static std::vector<std::string> split(const std::string& s, char c)
{
    std::vector<std::string> out; std::string cur;
    for (char x : s) { if (x == c) { out.push_back(cur); cur.clear(); } else cur += x; }
    out.push_back(cur); return out;
}
static std::string utf8(const String& s) { auto u = s.utf8(); return std::string(reinterpret_cast<const char*>(u.data()), u.length()); }
template<typename M> static auto valueOf(const M& m, const AST::Expression& e, const auto& known) { if constexpr (requires { evaluate(m, e, known); }) return evaluate(m, e, known); else return evaluate(e, known); } // the line of iOS 27 wants the module, too
static std::string quoted(const std::string& s)
{
    std::string o = "\"";
    for (unsigned char c : s) { if (c == '"' || c == '\\') { o += '\\'; o += c; } else if (c == '\n') o += "\\n"; else if (c == '\t') o += "\\t"; else if (c < 32) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); o += b; } else o += c; }
    return o + "\"";
}

struct Options {
    unsigned maxBindGroupsPlusVertexBuffers { 24 }, maxBindGroups { 4 }, workgroupStorage { 32768 }, invocations { 1024 }, sizeX { 1024 }, sizeY { 1024 }, sizeZ { 64 }, family { 9 };
    bool validation { false };
    std::vector<std::string> features { "shader-f16" };
    std::string msl;
};

// --- BindGroupLayout.mm createBindGroupLayout (only what the compiler gets to see) and ShaderModule.mm convertPipelineLayout
static bool parseLayout(const std::string& text, PipelineLayout& layout, std::string& error)
{
    static const std::map<std::string, TextureViewDimension> dims { { "1d", TextureViewDimension::OneDimensional }, { "2d", TextureViewDimension::TwoDimensional }, { "2da", TextureViewDimension::TwoDimensionalArray }, { "cube", TextureViewDimension::Cube }, { "cubea", TextureViewDimension::CubeArray }, { "3d", TextureViewDimension::ThreeDimensional } };
    uint32_t offsetsOfAll[3] = { 0, 0, 0 };
    uint32_t group = 0;
    for (auto& g : split(text, '|')) {
        BindGroupLayout bg; bg.group = group++;
        std::map<uint32_t, BindGroupLayoutEntry> entries;
        for (auto& e : split(g, ';')) {
            if (e.empty()) continue;
            auto f = split(e, ','); if (f.size() < 4) { error = "layout entry " + e; return false; }
            BindGroupLayoutEntry x; x.binding = x.webBinding = atoi(f[0].c_str()); x.visibility = OptionSet<ShaderStage>::fromRaw(atoi(f[1].c_str()));
            if (f[2] == "b") x.bindingMember = BufferBindingLayout { f[3] == "uniform" ? BufferBindingType::Uniform : f[3] == "storage" ? BufferBindingType::Storage : BufferBindingType::ReadOnlyStorage, f.size() > 4 && f[4] == "1", f.size() > 5 ? static_cast<uint64_t>(atoll(f[5].c_str())) : 0 };
            else if (f[2] == "s") x.bindingMember = SamplerBindingLayout { f[3] == "comparison" ? SamplerBindingType::Comparison : f[3] == "non" ? SamplerBindingType::NonFiltering : SamplerBindingType::Filtering };
            else if (f[2] == "t") x.bindingMember = TextureBindingLayout { f[3] == "float" ? TextureSampleType::Float : f[3] == "unfilterable" ? TextureSampleType::UnfilterableFloat : f[3] == "depth" ? TextureSampleType::Depth : f[3] == "sint" ? TextureSampleType::SignedInt : TextureSampleType::UnsignedInt, dims.at(f[4]), false };
            else if (f[2] == "x") { auto* format = parseTexelFormat(String::fromUTF8(f[4].c_str())); if (!format) { error = "storage format " + f[4]; return false; } x.bindingMember = StorageTextureBindingLayout { f[3] == "write" ? StorageTextureAccess::WriteOnly : f[3] == "read" ? StorageTextureAccess::ReadOnly : StorageTextureAccess::ReadWrite, *format, dims.at(f[5]) }; }
            else { error = "layout entry " + e; return false; }
            entries.emplace(x.binding, x);
        }
        constexpr ShaderStage stages[] = { ShaderStage::Vertex, ShaderStage::Fragment, ShaderStage::Compute };
        for (unsigned s = 0; s < 3; ++s) {
            uint32_t max = 0, buffers = 0, dynamic = 0; std::map<uint32_t, uint32_t> sizeIndex;
            for (auto& [binding, x] : entries) {
                if (!x.visibility.contains(stages[s])) continue;
                std::optional<uint32_t>* a[] = { &x.vertexArgumentBufferIndex, &x.fragmentArgumentBufferIndex, &x.computeArgumentBufferIndex }, *d[] = { &x.vertexBufferDynamicOffset, &x.fragmentBufferDynamicOffset, &x.computeBufferDynamicOffset };
                *a[s] = binding; max = std::max(max, binding);
                if (auto* b = std::get_if<BufferBindingLayout>(&x.bindingMember)) { sizeIndex[binding] = ++buffers; if (b->hasDynamicOffset) { *d[s] = (offsetsOfAll[s] + dynamic) / sizeof(uint32_t) + (s == 1 ? 3 : 0); dynamic += sizeof(uint32_t); } }
            }
            for (auto& [binding, i] : sizeIndex) { auto& x = entries.at(binding); std::optional<uint32_t>* z[] = { &x.vertexArgumentBufferSizeIndex, &x.fragmentArgumentBufferSizeIndex, &x.computeArgumentBufferSizeIndex }; *z[s] = i + max; }
            offsetsOfAll[s] += dynamic;
        }
        for (auto& [_, x] : entries) bg.entries.append(x);
        layout.bindGroupLayouts.append(bg);
    }
    return true;
}

// --- sizes that GlobalVariableRewriter limits to 8192 bytes per function
class Sizes : public AST::Visitor {
public:
    unsigned worst { 0 }, now { 0 }, line { 0 }; // names are already short ones here: the line tells which function it is
    void visit(AST::Function& f) override { now = 0; AST::Visitor::visit(f); if (now > worst) { worst = now; line = f.name().span().line; } }
    void visit(AST::VariableStatement& s) override { if (s.variable().flavor() == AST::VariableFlavor::Var && s.variable().storeType()) now += s.variable().storeType()->size(); AST::Visitor::visit(s); }
    using AST::Visitor::visit;
};

static const char* nameOf(InterpolationType t) { switch (t) { case InterpolationType::Flat: return "flat"; case InterpolationType::Linear: return "linear"; case InterpolationType::Perspective: return "perspective"; } return "?"; }
static const char* nameOf(InterpolationSampling t) { switch (t) { case InterpolationSampling::Center: return "center"; case InterpolationSampling::Centroid: return "centroid"; case InterpolationSampling::Sample: return "sample"; default: return "first/either"; } }
static std::string interpolation(const auto& i) { return i ? std::string(nameOf(i->type)) + "," + nameOf(i->sampling) : std::string(); }

static void members(const Type* type, std::optional<unsigned> location, const std::string& inter, std::vector<std::string>& out, std::set<std::string>& builtins)
{
    if (!type) return;
    auto one = [&](unsigned l, const Type* t, const std::string& i) { out.push_back("[" + std::to_string(l) + "," + quoted(utf8(t->toString())) + "," + quoted(i) + "]"); };
    if (auto* s = std::get_if<Types::Struct>(type)) {
        for (auto& m : s->structure.members()) { if (m.builtin()) builtins.insert(utf8(String(toString(*m.builtin())))); if (m.location() && !m.builtin()) one(*m.location(), m.type().inferredType(), interpolation(m.interpolation())); }
        return;
    }
    if (location) one(*location, type, inter);
}
static std::string join(const std::vector<std::string>& v) { std::string o; for (auto& s : v) o += (o.empty() ? "" : ",") + s; return o; }

static std::string functionAt(const std::vector<std::string>& lines, unsigned line)
{
    if (!line || line > lines.size()) return "";
    auto& l = lines[line - 1]; auto i = l.rfind("fn "); if (i == std::string::npos) return ""; auto e = l.find('(', i); return l.substr(i + 3, e == std::string::npos ? e : e - i - 3);
}

static std::string at(const Error& e, const std::vector<std::string>& lines)
{
    std::string line = e.lineNumber() && e.lineNumber() <= lines.size() ? lines[e.lineNumber() - 1] : "";
    return "{\"line\":" + std::to_string(e.lineNumber()) + ",\"col\":" + std::to_string(e.lineOffset()) + ",\"text\":" + quoted(utf8(e.message())) + ",\"source\":" + quoted(line.substr(0, 300)) + "}";
}

static std::string run(const std::vector<std::string>& job, const Options& o)
{
    std::string head = "{\"name\":" + quoted(job[0]);
    std::ifstream in(job[1], std::ios::binary); if (!in) return head + ",\"ok\":false,\"phase\":\"file\"}";
    std::stringstream buffer; buffer << in.rdbuf(); std::string text = buffer.str(); auto lines = split(text, '\n');
    auto source = String::fromUTF8(std::span<const char8_t>(reinterpret_cast<const char8_t*>(text.data()), text.size()));

    HashSet<String> features; for (auto& f : o.features) features.add(String::fromUTF8(f.c_str()));
    auto t0 = MonotonicTime::now();
    auto check = staticCheck(source, std::nullopt, Configuration {
        .maxBuffersPlusVertexBuffersForVertexStage = o.maxBindGroupsPlusVertexBuffers,
        .maxBuffersForFragmentStage = o.maxBindGroups,
        .maxBuffersForComputeStage = o.maxBindGroups,
        .maximumCombinedWorkgroupVariablesSize = o.workgroupStorage,
        .supportedFeatures = std::move(features)
    });
    auto t1 = MonotonicTime::now(); auto ms = [](auto d) { char b[32]; snprintf(b, sizeof b, "%.3f", d.milliseconds()); return std::string(b); };
    head += ",\"wgsl\":" + std::to_string(text.size()) + ",\"check\":" + ms(t1 - t0);
    if (auto* failed = std::get_if<FailedCheck>(&check)) { std::vector<std::string> v; for (auto& e : failed->errors) v.push_back(at(e, lines)); return head + ",\"ok\":false,\"phase\":\"createShaderModule\",\"errors\":[" + join(v) + "]}"; }
    auto& ast = std::get<SuccessfulCheck>(check).ast;

    Sizes sizes; sizes.AST::Visitor::visit(ast); head += ",\"locals\":" + std::to_string(sizes.worst) + ",\"localsIn\":" + quoted(functionAt(lines, sizes.line));
    std::vector<std::string> reflection; Vector<std::pair<String, ShaderStage>> entryPoints;
    for (auto& e : ast->callGraph().entrypoints()) {
        std::vector<std::string> ins, outs; std::set<std::string> bin, bout;
        for (auto& p : e.function.parameters()) { if (p.role() != AST::ParameterRole::UserDefined) continue; if (p.builtin()) bin.insert(utf8(String(toString(*p.builtin())))); members(p.typeName().inferredType(), p.location(), interpolation(p.interpolation()), ins, bin); }
        if (auto* r = e.function.maybeReturnType()) { if (e.function.returnTypeBuiltin()) bout.insert(utf8(String(toString(*e.function.returnTypeBuiltin())))); members(r->inferredType(), e.function.returnTypeBuiltin() ? std::nullopt : std::optional<unsigned>(e.function.returnTypeLocation().value_or(0)), interpolation(e.function.returnTypeInterpolation()), outs, bout); }
        auto list = [](auto& s) { std::vector<std::string> v; for (auto& x : s) v.push_back(quoted(x)); return join(v); };
        const char* stage = e.stage == ShaderStage::Vertex ? "vertex" : e.stage == ShaderStage::Fragment ? "fragment" : "compute";
        reflection.push_back("{\"entry\":" + quoted(utf8(e.originalName)) + ",\"stage\":\"" + stage + "\",\"in\":[" + join(ins) + "],\"out\":[" + join(outs) + "],\"builtinIn\":[" + list(bin) + "],\"builtinOut\":[" + list(bout) + "]}");
        if (job[2].empty() || utf8(e.originalName) == job[2]) entryPoints.append({ e.originalName, e.stage });
    }
    head += ",\"entryPoints\":[" + join(reflection) + "]";
    if (entryPoints.isEmpty()) return head + ",\"ok\":false,\"phase\":\"entry point\"}";

    double prepareMs = 0, generateMs = 0; size_t mslSize = 0; std::vector<std::string> per, errors; std::string phase;
    for (auto& [entry, stage] : entryPoints) { // as in Safari: one library per pipeline and stage
        PipelineLayout layout; std::string why; bool automatic = job[3] == "auto";
        if (!automatic && !parseLayout(job[3], layout, why)) return head + ",\"ok\":false,\"phase\":" + quoted(why) + "}";
        auto t2 = MonotonicTime::now(); auto prepared = prepare(ast, entry, automatic || layout.bindGroupLayouts.isEmpty() ? nullptr : &layout); auto t3 = MonotonicTime::now(); prepareMs += (t3 - t2).milliseconds();
        if (auto* e = std::get_if<Error>(&prepared)) { errors.push_back(at(*e, lines)); phase = "pipeline (prepare) " + utf8(entry); continue; }
        auto& result = std::get<PrepareResult>(prepared); auto it = result.entryPoints.find(entry);
        if (it == result.entryPoints.end()) { phase = "pipeline: no entry point " + utf8(entry); errors.push_back("{}"); continue; }
        auto& info = it->value; HashMap<String, ConstantValue> constants; bool bad = false;
        for (auto& kvp : info.specializationConstants) { if (!kvp.value.defaultValue) continue; auto v = valueOf(ast.get(), *kvp.value.defaultValue, constants); if (!v) { bad = true; continue; } constants.add(kvp.value.mangledName, *v); }
        if (bad) { phase = "pipeline: Failed to evaluate override value " + utf8(entry); errors.push_back("{}"); continue; }
        std::string extra = ",\"bindings\":" + std::to_string(info.bindingCount) + ",\"workgroup\":" + std::to_string(info.sizeForWorkgroupVariables);
        if (auto* c = std::get_if<Reflection::Compute>(&info.typedEntryPoint)) {
            auto value = [&](const AST::Expression* x) -> long long { if (!x) return 1; auto v = valueOf(ast.get(), *x, constants); return v ? v->integerValue() : -1; };
            long long x = value(c->workgroupSize.width), y = value(c->workgroupSize.height), z = value(c->workgroupSize.depth);
            extra += ",\"size\":[" + std::to_string(x) + "," + std::to_string(y) + "," + std::to_string(z) + "]";
            if (info.sizeForWorkgroupVariables > o.workgroupStorage || x < 1 || y < 1 || z < 1 || x > o.sizeX || y > o.sizeY || z > o.sizeZ || x * y * z > o.invocations) { phase = "pipeline: workgroup size or storage " + utf8(entry); errors.push_back("{\"text\":\"workgroup size or storage above the limits of the device\"}"); }
        }
        if (!automatic) { // smallest sizes of the buffers, as WebKit checks them when it draws
            std::vector<std::string> m; unsigned g = 0; for (auto& bg : layout.bindGroupLayouts) { for (auto& x : bg.entries) if (auto* b = std::get_if<BufferBindingLayout>(&x.bindingMember); b && b->minBindingSize) m.push_back("[" + std::to_string(g) + "," + std::to_string(x.binding) + "," + std::to_string(b->minBindingSize) + "]"); g++; }
            extra += ",\"min\":[" + join(m) + "]";
        }
        auto t4 = MonotonicTime::now(); auto generated = generate(ast, result, constants, DeviceState { .appleGPUFamily = o.family, .shaderValidationEnabled = o.validation }); auto t5 = MonotonicTime::now(); generateMs += (t5 - t4).milliseconds();
        if (auto* e = std::get_if<Error>(&generated)) { errors.push_back(at(*e, lines)); phase = "pipeline (generate) " + utf8(entry); continue; }
        auto msl = utf8(std::get<String>(generated)); mslSize += msl.size();
        per.push_back("{\"entry\":" + quoted(utf8(entry)) + ",\"msl\":" + std::to_string(msl.size()) + ",\"prepare\":" + ms(t3 - t2) + ",\"generate\":" + ms(t5 - t4) + extra + "}");
        if (!o.msl.empty()) { std::string n = job[0] + "." + utf8(entry); for (auto& c : n) if (!isalnum(static_cast<unsigned char>(c)) && c != '.' && c != '-' && c != '_') c = '_'; std::ofstream(o.msl + "/" + n + ".metal") << msl; }
    }
    char t[160]; snprintf(t, sizeof t, ",\"prepare\":%.3f,\"generate\":%.3f,\"msl\":%zu", prepareMs, generateMs, mslSize); head += t;
    head += ",\"libraries\":[" + join(per) + "]";
    if (!errors.empty()) return head + ",\"ok\":false,\"phase\":" + quoted(phase) + ",\"errors\":[" + join(errors) + "]}";
    return head + ",\"ok\":true}";
}

int main(int argc, char** argv)
{
    WTF::initializeMainThread();
    Options o; const char* jobsFile = nullptr;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i]; auto value = [&](const char* k) -> const char* { size_t n = strlen(k); return a.compare(0, n, k) ? nullptr : argv[i] + n; };
        if (auto v = value("--features=")) o.features = split(v, ','); else if (auto v = value("--family=")) o.family = atoi(v); else if (auto v = value("--groups=")) o.maxBindGroups = atoi(v); else if (auto v = value("--groups-plus-buffers=")) o.maxBindGroupsPlusVertexBuffers = atoi(v);
        else if (auto v = value("--workgroup=")) o.workgroupStorage = atoi(v); else if (auto v = value("--invocations=")) o.invocations = atoi(v); else if (auto v = value("--msl=")) o.msl = v; else if (a == "--validation") o.validation = true; else jobsFile = argv[i];
    }
    if (!jobsFile) { fprintf(stderr, "wgcheck [--features=a,b] [--family=9] [--groups=4] [--groups-plus-buffers=24] [--workgroup=32768] [--msl=folder] jobs.tsv\n"); return 2; }
    std::ifstream in(jobsFile); std::vector<std::vector<std::string>> jobs; std::string line; while (std::getline(in, line)) { if (line.empty()) continue; auto f = split(line, '\t'); f.resize(4); if (f[3].empty()) f[3] = "auto"; jobs.push_back(f); }

    struct Shared { volatile size_t now; volatile bool begun; }; auto* shared = static_cast<Shared*>(mmap(nullptr, sizeof(Shared), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0));
    size_t from = 0; bool bad = false;
    while (from < jobs.size()) {
        shared->now = from; shared->begun = false; fflush(stdout); pid_t child = fork();
        if (!child) { struct rlimit no { 0, 0 }; setrlimit(RLIMIT_CORE, &no); for (size_t i = from; i < jobs.size(); ++i) { shared->now = i; auto r = run(jobs[i], o); printf("%s\n", r.c_str()); fflush(stdout); } _exit(0); }
        int status = 0; waitpid(child, &status, 0); if (WIFEXITED(status) && !WEXITSTATUS(status)) break;
        size_t i = shared->now; bad = true; printf("{\"name\":%s,\"ok\":false,\"phase\":\"crash\",\"errors\":[{\"text\":\"the compiler stops with signal %d (in Safari: the graphics process dies)\"}]}\n", quoted(jobs[i][0]).c_str(), WIFSIGNALED(status) ? WTERMSIG(status) : -1); fflush(stdout); from = i + 1;
    }
    return bad;
}
END_OF_FILE
put check.mjs << 'END_OF_FILE'
// node check.mjs jobs <status> <out>    writes every WGSL text of the page to <out>/wgsl and the list of work to <out>/jobs.tsv
// node check.mjs table <out> [short]    reads what wgcheck has answered (<out>/result.jsonl), repeats the checks of WebKit's createRenderPipeline on every pair of stages, prints the table; 1 = something fails
import fs from 'node:fs'; import path from 'node:path'; import { pathToFileURL } from 'node:url'; import { registerHooks } from 'node:module';
const [what, A, B] = process.argv.slice(2);
if (what === 'jobs') {
  const at = p => path.join(path.resolve(A), p), out = path.resolve(B), three = at('../vendor/three'), load = p => import(pathToFileURL(at(p)).href), say = (n, e) => console.log(`NOT CHECKED ${n}: ${String(e?.message || e).split('\n')[0]}`), jobs = [], renders = [], files = new Map();
  registerHooks({ resolve: (s, c, next) => next(s === 'three' ? pathToFileURL(three + '/build/three.module.js').href : s.startsWith('three/addons/') ? pathToFileURL(`${three}/examples/jsm/${s.slice(13)}`).href : s, c) });
  fs.rmSync(out + '/wgsl', { recursive: true, force: true }); fs.mkdirSync(out + '/wgsl', { recursive: true });
  const add = (name, text, entry = '', layout = 'auto', more = {}) => { let f = files.get(text); if (!f) { f = `${out}/wgsl/${files.size}.wgsl`; fs.writeFileSync(f, text); files.set(text, f); } return jobs.push({ name, file: f, entry, layout, ...more }) - 1; };
  // --- translated programs. The head of the vertex stage is put together by the function of the layer itself, taken from its source; layouts as in layoutOf() there; which textures stand in the shared group 2: src/wg/shared.js
  const layer = fs.readFileSync(at('src/wg/layer.js'), 'utf8'), from = layer.indexOf('function vertexText('), vertexText = new Function('return ' + layer.slice(from, layer.indexOf('\n  }\n', from) + 4))();
  const { openPack, sharedTextures, split, placed, widened, textureEntry, isComparison } = await load('src/wg/shared.js'), PACK = openPack(JSON.parse(fs.readFileSync(at('assets/wg/programs.json'), 'utf8'))).programs, room = sharedTextures(PACK, { maxSampledTexturesPerShaderStage: 44, maxSamplersPerShaderStage: 22 }), NAME = { 'unfilterable-float': 'unfilterable', 'non-filtering': 'non', '2d-array': '2da' };
  const entry = ({ binding, visibility, texture: t, sampler: s }) => [binding, visibility, ...(t ? ['t', NAME[t.sampleType] || t.sampleType, NAME[t.viewDimension] || t.viewDimension] : ['s', NAME[s.type] || s.type])].join(), places = meta => split(meta, room);
  const entriesOf = (meta, cls) => { const { own, shared } = places(meta); return [own.flatMap(k => { const [, , [t, seen], s] = meta.textures[k], plain = !s || !!(cls & 1 << k); return [textureEntry(k * 2, seen, t, plain), ...(s ? [{ binding: k * 2 + 1, visibility: s[1], sampler: { type: isComparison(s[0]) ? 'comparison' : plain ? 'non-filtering' : 'filtering' } }] : [])]; }), ...(shared.length ? [room.entries] : [])]; };
  const layoutOf = (meta, cls) => ['0,3,b,uniform,1,0', ...entriesOf(meta, cls).map(l => l.map(entry).join(';'))].join('|');
  const FORMAT = { 'vec3<f32>': ['float32x3', 'f', 3], 'vec2<f32>': ['float32x2', 'f', 2], 'vec4<f32>': ['float32x4', 'f', 4], f32: ['float32', 'f', 1] }, plainReads = V => V.attrs.map(([l, , t], i) => (FORMAT[t] ? [l, FORMAT[t][0], i, FORMAT[t][1], FORMAT[t][2], 0, FORMAT[t][2]] : [l, null, [0, 0, 0, 1]])), names = {};
  for (const meta of PACK) { const P = places(meta), all = entriesOf(meta, 0).flat(), room_ = [1, 2].map(bit => ['texture', 'sampler'].map(k => all.filter(e => e[k] && e.visibility & bit).length));
    const id = names[meta.name] = (names[meta.name] || 0) + 1, program = meta.name + (id > 1 ? '#' + id : ''), done = new Set(), pipes = meta.pipes || [];
    const pair = (d, reads, turn, zo, cls, more) => { const L = layoutOf(meta, cls), k = JSON.stringify([reads, turn, zo, cls]); if (done.has(k) && !d) return; done.add(k); const c = (cls ? ':c' + cls : '') + more; const V = placed(vertexText(meta, reads, turn, zo), P), F = placed('diagnostic(off, derivative_uniformity);\n' + meta.fs, P), name = `${program} vs${turn ? '' : ':canvas'}${zo ? '' : ':gl-depth'}${c}`;
      renders.push({ program, d: d || null, reads, room: room_, outs: meta.outs, v: add(name, V, 'main', L, { stage: 'v' }), f: add(`${program} fs${c}`, F, 'main', L, { stage: 'f' }) }); if (d && widened(F) !== F) add(`${program} fs${c}:32 bits`, widened(F), 'main', L); if (d && widened(V) !== V) add(`${name}:32 bits`, widened(V), 'main', L); };
    pipes.forEach((d, i) => pair(d, JSON.parse(d.v)[1], !d.o, !!d.s[7], d.c, pipes.length > 1 ? ':p' + i : ''));
    for (const reads of pipes.length ? new Map(pipes.map(d => [d.v, JSON.parse(d.v)[1]])).values() : [plainReads(meta.vs)]) for (const turn of [true, false]) for (const zo of [true, false]) pair(null, reads, turn, zo, pipes[0]?.c || 0, pipes.length ? ':other' : ':never drawn'); // both directions, both ranges of depth, recorded or not
  }
  // --- compute kernels. rays (src/wg/rays): layouts made by the browser; path tracer (src/gpu): as in tracer.js and scene.js
  try { const kernel = (n, f, o) => { try { add(`rays ${n}`, f(o).code, 'main'); } catch (e) { say(n, e); } }, K = await load('src/wg/rays/wgsl/passes.wgsl.js'); for (const [n, f] of Object.entries(K)) { if (typeof f !== 'function' || !/Kernel$/.test(n)) continue; const s = n.replace('Kernel', ''); kernel(s, f, {}); if (!/^(trace|shade)$/.test(s)) continue; kernel(`${s} list`, f, { source: 'list' }); kernel(`${s} wg32`, f, { wg: 32 });
    if (s === 'trace') for (const how of [{ loop: 'if' }, { sort: false }, { stack: 16 }, { shared: 1 }, { loop: 'persist' }, { loop: 'persist', sort: false }]) kernel(`${s} list ${Object.entries(how)}`, f, { source: 'list', ...how }); } } catch (e) { say('rays', e); }
  try { const { sources } = await load('src/gpu/tracer.js'), { ARRAYS } = await load('src/gpu/pictures.js'), { plan } = await load('src/gpu/wgsl/path.wgsl.js'), b = kind => i => `${i},4,b,${kind},0,0`, scene = ['0,4,b,uniform,0,0', ...[1, 2, 3, 4].map(b('read')), '5,4,t,float,2d', '6,4,s,filtering', '7,4,s,filtering', '8,4,t,float,2da', ...Array.from({ length: ARRAYS * 2 }, (_, i) => `${9 + i},4,t,float,2da`)].join(';') + '|' + [0, 1, 2, 3].map(b('storage')).join(';');
    for (const [n, parts] of Object.entries(sources())) add(`gpu ${n}`, parts.join('\n'), n, scene); add('gpu plan', plan, 'plan', `${b('read')(0)};${b('storage')(1)}`); } catch (e) { say('gpu', e); }
  try { const { filmSources } = await load('src/gpu/film.js'); for (const [n, parts] of Object.entries(filmSources())) for (const e of n === 'compose' ? ['corner', n] : [n]) add(`gpu film ${e}`, parts.join('\n'), e); } catch (e) { say('gpu film', e); }
  // --- small modules written where they are used: the text behind `code:`, with both values of the switches in it
  for (const f of ['src/wg/layer.js', 'src/wg/rays/bench.js', 'src/gpu/pictures.js']) { const t = fs.readFileSync(at(f), 'utf8'); let n = 0; for (const [, s] of t.matchAll(/(?:code: |const SH\w+ = )(`(?:[^`\\]|\\.)*`|'(?:[^'\\]|\\.)*')/g)) { if (!/@(vertex|compute)/.test(s)) continue; for (const flat of /\bflat\b/.test(s) ? [true, false] : [true]) try { const code = new Function('flat', 'return ' + s)(flat); for (const [, e] of code.matchAll(/@(?:vertex|fragment|compute)[^;{]*?fn (\w+)/g)) add(`${path.basename(f)} ${n}${flat ? '' : ' 3d'} ${e}`, code, e); } catch (e) { say(`${f} ${n}`, e); } n++; } }
  fs.writeFileSync(out + '/state.json', JSON.stringify({ jobs, renders })); fs.writeFileSync(out + '/jobs.tsv', jobs.map(j => [j.name, j.file, j.entry, j.layout].join('\t')).join('\n') + '\n');
} else {
  const { jobs, renders } = JSON.parse(fs.readFileSync(A + '/state.json')), R = fs.readFileSync(A + '/result.jsonl', 'utf8').trim().split('\n').map(l => JSON.parse(l)), bad = [], list = new Map(), most = { variables: 0, components: 0, buffers: 0, textures: 0, samplers: 0, locals: 0 };
  // limits that count: what the device gets (index.js) where it asks for the most, the default where it does not. iPhones from A13 on: 124 124 12 30 44 22; older devices and virtual Macs: 16 64 8 16 16 16
  const asked = fs.readFileSync(process.env.STATUS + '/src/wg/index.js', 'utf8'), lim = (k, phone, plain) => (asked.includes(`'${k}'`) ? phone : plain), LIMIT = { variables: lim('maxInterStageShaderVariables', 124, 16), components: lim('maxInterStageShaderComponents', 124, 64), buffers: lim('maxVertexBuffers', 12, 8), attributes: lim('maxVertexAttributes', 30, 16), stride: lim('maxVertexBufferArrayStride', 65532, 2048), bytes: lim('maxColorAttachmentBytesPerSample', 64, 32), textures: lim('maxSampledTexturesPerShaderStage', 44, 16), samplers: lim('maxSamplersPerShaderStage', 22, 16) };
  const parts = t => +(/^vec(\d)/.exec(t)?.[1] || 1), kind = t => (/u32/.test(t) ? 'uint' : /i32/.test(t) ? 'sint' : 'float'), STEADY = 'perspective,center', FLOATS = { r8unorm: 1, rg8unorm: 2, rgba8unorm: 4, 'rgba8unorm-srgb': 4, bgra8unorm: 4, 'bgra8unorm-srgb': 4, rgb10a2unorm: 4, r16float: 1, rg16float: 2, rgba16float: 4, r32float: 1, rg32float: 2, rgba32float: 4, rg11b10ufloat: 3 }, WHOLE = { r8uint: 1, r16uint: 1, rg16uint: 2, rgba16uint: 4, r32uint: 1, rg32uint: 2, rgba32uint: 4, rgba8uint: 4 }, COST = { r8unorm: 1, rg8unorm: 2, r16float: 2, rg16float: 4, rgba16float: 8, r32float: 4, rg32float: 8, rgba32float: 16, r8uint: 1, r16uint: 2, rg16uint: 4, r32uint: 4, rg32uint: 8, rgba32uint: 16, rgba16uint: 8 };
  const pipeline = ({ v, f, d, reads, room, outs }) => { // RenderPipeline.mm: errorValidatingInterstageShaderInterfaces, createVertexDescriptor, textureFormatAllowedForRetunType, createRenderPipeline
    const e = [], V = R[v].entryPoints?.[0], F = R[f].entryPoints?.[0]; if (!V || !F) return e; const by = new Map(V.out.map(o => [o[0], o])); let sum = 0, got = F.builtinIn.filter(b => /front_facing|sample/.test(b)).length;
    for (const [l, t] of V.out) { sum += parts(t); most.variables = Math.max(most.variables, l + 1); if (l >= LIMIT.variables) e.push(`location ${l} >= maxInterStageShaderVariables ${LIMIT.variables}`); } most.components = Math.max(most.components, sum); if (sum > LIMIT.components) e.push(`${sum} numbers between the stages, maxInterStageShaderComponents is ${LIMIT.components}`);
    for (const [l, t, i] of F.in) { got += parts(t); const o = by.get(l); if (!o || o[1] !== t) e.push(`fragment input ${l} is ${t}, the vertex stage writes ${o?.[1]}`); else if ((o[2] || STEADY) !== (i || STEADY)) e.push(`interpolation of ${l}: ${o[2]} and ${i}`); } if (got > LIMIT.components && sum <= LIMIT.components) e.push(`${got} numbers into the fragment stage`);
    for (const stage of room) for (const [k, n] of [['textures', stage[0]], ['samplers', stage[1]]]) { most[k] = Math.max(most[k], n); if (n > LIMIT[k]) e.push(`${n} ${k} in one stage`); } for (const [l] of V.in) if (l >= LIMIT.attributes) e.push('attribute ' + l); if (!d) return e;
    const [lay] = JSON.parse(d.v), blend = d.s[4], mask = d.s[5], size = f => { const [, , b, n] = /^(\D+?)(\d+)(?:x(\d))?$/.exec(f); return b / 8 * (n || 1); }, have = new Map(reads.filter(r => r[1]).map(r => [r[0], r])), out = new Map(F.out.map(o => [o[0], o[1]])); let bytes = 0; most.buffers = Math.max(most.buffers, lay.length); if (lay.length > LIMIT.buffers) e.push(`${lay.length} vertex buffers`);
    lay.forEach(([stride], i) => { if (stride > LIMIT.stride || stride % 4) e.push('arrayStride ' + stride); for (const r of reads) if (r[1] && r[2] === i && stride && size(r[1]) > stride) e.push(`attribute ${r[0]} ${r[1]} is longer than its stride ${stride}`); }); for (const [l, t] of V.in) { const r = have.get(l), k = r && (/uint/.test(r[1]) ? 'uint' : /sint/.test(r[1]) ? 'sint' : 'float'); if (!r || k !== kind(t)) e.push(`attribute ${l} is ${t}, the buffer has ${r?.[1]}`); }
    d.t.forEach((format, i) => { if (!format) return; const t = out.get(i), n = COST[format] || 8, a = Math.min(4, n); bytes = Math.ceil(bytes / a) * a + n; if (!t && i < outs && mask) e.push(`target ${i} is not written`); if (blend && i < outs && format in WHOLE && !/int$/.test(format)) e.push('blending on ' + format); if (t && (kind(t) !== (format in WHOLE ? 'uint' : 'float') || !(parts(t) >= (FLOATS[format] || WHOLE[format])))) e.push(`target ${i} is ${format}, the shader writes ${t}`); }); if (bytes > LIMIT.bytes) e.push(`${bytes} bytes per sample`); if (F.builtinOut.includes('frag_depth') && !d.d) e.push('frag_depth without a depth buffer'); if (!d.t.some(Boolean) && !d.d) e.push('no target'); return e;
  };
  const fault = (n, t) => { if (!list.has(t)) { list.set(t, []); bad.push(t); } list.get(t).push(n); }, time = r => (r.check || 0) + (r.prepare || 0) + (r.generate || 0), rows = new Map(), row = k => rows.get(k) || rows.set(k, { pipes: 0, ok: true, wgsl: 0, msl: 0, ms: 0 }).get(k), sum = (o, r) => { o.ok &&= r.ok; o.wgsl = Math.max(o.wgsl, r.wgsl || 0); o.msl = Math.max(o.msl, r.msl || 0); o.ms = Math.max(o.ms, time(r)); };
  for (const r of R) { most.locals = Math.max(most.locals, r.locals || 0); if (!r.ok) fault(r.name, `${r.phase}: ${(r.errors || []).map(e => `${e.line ? `${e.line}:${e.col} ` : ''}${e.text || ''}${e.source ? '\n        ' + e.source : ''}`).join('\n      ')}`); } renders.forEach(p => { const e = new Set(pipeline(p)); for (const t of e) fault(R[p.v].name.replace(' vs', ''), 'createRenderPipeline: ' + t); const v = row(`${p.program} | vertex`), f = row(`${p.program} | fragment`); if (p.d) { v.pipes++; f.pipes++; } sum(v, R[p.v]); sum(f, R[p.f]); if (e.size) v.ok = f.ok = false; }); jobs.forEach((j, i) => { if (!j.stage) sum(row(`${j.name} |`), R[i]); });
  if (B !== 'short') { console.log('| program | stage | result | pipelines | WGSL | MSL | ms |\n|---|---|---|---|---|---|---|'); for (const [k, o] of rows) console.log(`| ${k} | ${o.ok ? 'ok' : 'FAILS'} | ${o.pipes || '-'} | ${o.wgsl} | ${o.msl} | ${o.ms.toFixed(1)} |`); }
  const real = renders.filter(p => p.d), slow = [...R].sort((a, b) => time(b) - time(a))[0]; console.log(`\n${R.length} compilations of ${new Set(jobs.map(j => j.file)).size} texts, ${renders.length} pairs of stages: ${bad.length ? bad.length + ' faults' : 'no fault'}. ${R.reduce((a, r) => a + time(r), 0).toFixed(0)} ms in all, the ${real.length} recorded pipelines ${real.reduce((a, p) => a + time(R[p.v]) + time(R[p.f]), 0).toFixed(0)} ms and ${(real.reduce((a, p) => a + (R[p.v].msl || 0) + (R[p.f].msl || 0), 0) / 1e6).toFixed(2)} MB of MSL. Slowest: ${slow.name} ${time(slow).toFixed(1)} ms`);
  console.log(`most used (limit): ${Object.entries(most).map(([k, v]) => `${k} ${v}${k === 'locals' ? ' bytes in one function (8192)' : ` (${LIMIT[k]})`}`).join(', ')}`); for (const t of bad) { const n = list.get(t); console.log(`FAULT ${t}\n    in ${n.slice(0, 6).join(', ')}${n.length > 6 ? ` and ${n.length - 6} more` : ''}`); } process.exit(bad.length ? 1 : 0);
}
END_OF_FILE

# ---------------------------------------------------------------- build and run
[ -e "$W/build/build.ninja" ] || cmake -G Ninja -S "$W/src" -B "$W/build" -DPORT=JSCOnly -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DUSE_SYSTEM_MALLOC=ON -DENABLE_STATIC_JSC=ON -DENABLE_TOOLS=OFF -DENABLE_API_TESTS=OFF -DDEVELOPER_MODE=OFF -DENABLE_JIT=OFF -DUSE_THIN_ARCHIVES=OFF "-DCHECKER_DIR=$C" > "$W/build.log" 2>&1 || { tail -20 "$W/build.log"; exit 2; }
[ -x "$W/build/bin/wgcheck" ] || echo "building (some minutes, log: $W/build.log)"; nice -n 10 ninja -C "$W/build" -j "$JOBS" wgcheck >> "$W/build.log" 2>&1 || { grep -A5 'error:' "$W/build.log" | tail -20; exit 2; }
node "$C/check.mjs" jobs "$STATUS" "$OUT"; if [ "$MSL" ]; then rm -rf "$OUT/msl"; mkdir -p "$OUT/msl"; echo "MSL: $OUT/msl"; fi
"$W/build/bin/wgcheck" ${MSL:+"--msl=$OUT/msl"} "$OUT/jobs.tsv" > "$OUT/result.jsonl" || true
echo "$T"; node "$C/check.mjs" table "$OUT" $SHORT
