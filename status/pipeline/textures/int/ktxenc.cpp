// Small KTX2 encoder front end for hand-made mip chains (own mip filters: linear-light albedo, slope-variance -> roughness).
//   ktxenc enc in.raw out.ktx2 [--uastc] [--srgb] [--q 255] [--clevel 4] [--rdo 1.0] [--dict 4096] [--skip rms] [--zstd 19] [--level 2] [--alpha] [--layers 1] [--threads 2]
//   ktxenc dec in.ktx2 out.raw            (transcodes every level to RGBA8, same container as the input; the layers of an array one after the other)
// raw container: "TXR1", u32 levels, then per level u32 w, u32 h, w*h*4 bytes RGBA8 (first row = v 0). --layers n: n such chains one after the other, stored as a 2D array.
// Links against the Basis Universal objects made by ../build_basisu.sh (Apache-2.0).
#include "encoder/basisu_comp.h"
#include "transcoder/basisu_transcoder.h"
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
using namespace basisu;
static bool rd(FILE* f, void* p, size_t n) { return fread(p, 1, n, f) == n; }
int main(int c, char** v) {
  if (c < 4) { fprintf(stderr, "usage: ktxenc enc|dec in out [options]\n"); return 2; }
  bool uastc = false, srgb = false, alpha = false; int q = 255, clevel = 4, zstd = 19, level = 2, threads = 2; float rdo = 0, skip = 0; int dict = 4096; uint32_t layers = 1;
  for (int i = 4; i < c; i++) { std::string a = v[i]; auto n = [&] { return atof(v[++i]); };
    if (a == "--uastc") uastc = true; else if (a == "--srgb") srgb = true; else if (a == "--alpha") alpha = true; else if (a == "--q") q = (int)n(); else if (a == "--clevel") clevel = (int)n();
    else if (a == "--rdo") rdo = (float)n(); else if (a == "--zstd") zstd = (int)n(); else if (a == "--dict") dict = (int)n(); else if (a == "--skip") skip = (float)n(); else if (a == "--level") level = (int)n(); else if (a == "--threads") threads = (int)n(); else if (a == "--layers") layers = (uint32_t)n(); else { fprintf(stderr, "unknown option %s\n", v[i]); return 2; } }
  basisu_encoder_init(false, false);
  if (!strcmp(v[1], "dec")) {
    uint8_vec d; if (!read_file_to_vec(v[2], d)) { fprintf(stderr, "cannot read\n"); return 1; }
    basist::ktx2_transcoder t; if (!t.init(d.data(), (uint32_t)d.size()) || !t.start_transcoding()) { fprintf(stderr, "not a transcodable KTX2\n"); return 1; }
    FILE* o = fopen(v[3], "wb"); uint32_t L = t.get_levels(); fwrite("TXR1", 1, 4, o); fwrite(&L, 4, 1, o);
    for (uint32_t k = 0; k < std::max(1u, t.get_layers()); k++) for (uint32_t l = 0; l < L; l++) { basist::ktx2_image_level_info I; t.get_image_level_info(I, l, k, 0); uint32_t w = I.m_orig_width, h = I.m_orig_height; std::vector<uint8_t> px((size_t)w * h * 4);
      if (!t.transcode_image_level(l, k, 0, px.data(), w * h, basist::transcoder_texture_format::cTFRGBA32)) { fprintf(stderr, "level %u failed\n", l); return 1; }
      fwrite(&w, 4, 1, o); fwrite(&h, 4, 1, o); fwrite(px.data(), 1, px.size(), o); }
    fclose(o); return 0;
  }
  FILE* f = fopen(v[2], "rb"); char m[4]; uint32_t L = 0; if (!f || !rd(f, m, 4) || memcmp(m, "TXR1", 4) || !rd(f, &L, 4)) { fprintf(stderr, "bad input\n"); return 1; }
  basis_compressor_params P; P.m_source_mipmap_images.resize(layers); if (layers > 1) P.m_tex_type = basist::cBASISTexType2DArray;
  for (uint32_t k = 0; k < layers; k++) for (uint32_t l = 0; l < L; l++) { uint32_t w, h; rd(f, &w, 4); rd(f, &h, 4); std::vector<uint8_t> px((size_t)w * h * 4); if (!rd(f, px.data(), px.size())) { fprintf(stderr, "short read\n"); return 1; }
    image I(w, h); for (uint32_t y = 0; y < h; y++) for (uint32_t x = 0; x < w; x++) { const uint8_t* p = &px[(size_t)(y * w + x) * 4]; I(x, y) = color_rgba(p[0], p[1], p[2], alpha ? p[3] : 255); }
    if (!l) P.m_source_images.push_back(I); else P.m_source_mipmap_images[k].push_back(I); }
  fclose(f);
  job_pool jp(threads); P.m_pJob_pool = &jp; P.m_multithreading = threads > 1; P.m_status_output = false; P.m_print_stats = false; P.m_compute_stats = false; P.m_read_source_images = false; P.m_write_output_basis_or_ktx2_files = false;
  P.m_create_ktx2_file = true; P.m_perceptual = srgb; P.m_mip_srgb = srgb; P.m_ktx2_srgb_transfer_func = srgb; P.m_check_for_alpha = alpha; P.m_force_alpha = alpha; P.m_uastc = uastc;
  if (uastc) { static const uint32_t F[5] = { cPackUASTCLevelFastest, cPackUASTCLevelFaster, cPackUASTCLevelDefault, cPackUASTCLevelSlower, cPackUASTCLevelVerySlow }; P.m_pack_uastc_ldr_4x4_flags = F[level < 0 ? 0 : level > 4 ? 4 : level];
    if (rdo > 0) { P.m_rdo_uastc_ldr_4x4 = true; P.m_rdo_uastc_ldr_4x4_quality_scalar = rdo; P.m_rdo_uastc_ldr_4x4_dict_size = dict; P.m_rdo_uastc_ldr_4x4_multithreading = threads > 1; if (skip > 0) { P.m_rdo_uastc_ldr_4x4_skip_block_rms_thresh = skip; P.m_rdo_uastc_ldr_4x4_max_allowed_rms_increase_ratio = 20.0f; } }
    P.m_ktx2_uastc_supercompression = basist::KTX2_SS_ZSTANDARD; P.m_ktx2_zstd_supercompression_level = zstd; }
  else { P.m_etc1s_quality_level = q; P.m_compression_level = clevel; }
  basis_compressor C; if (!C.init(P)) { fprintf(stderr, "init failed\n"); return 1; } auto e = C.process(); if (e != basis_compressor::cECSuccess) { fprintf(stderr, "encode error %d\n", (int)e); return 1; }
  const uint8_vec& o = C.get_output_ktx2_file(); if (!write_data_to_file(v[3], o.data(), o.size())) { fprintf(stderr, "cannot write\n"); return 1; }
  printf("%zu\n", (size_t)o.size()); return 0;
}
