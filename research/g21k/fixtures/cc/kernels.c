/* SHARC Lab original test kernels for the g21k compiler (2026-12-26). No comments below: cc1 reads preprocessed C. */
float fmul(float a, float b) { return a * b; }
float madd(float a, float b, float c) { return a * b + c; }
void gain_block(float *out, const float *in, float g, int n) { int i; for (i = 0; i < n; i++) out[i] = in[i] * g; }
