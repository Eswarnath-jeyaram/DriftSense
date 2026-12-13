// Reads records from stdin: 512 samples, current_a, temp_c, update(0/1). Prints 12 features, e_high, ae, z, drift, tier.
#include <stdio.h>
#include "../driftsense_node/ds_core.h"
int main(void) {
  static float w[DS_N];
  float cur, temp; int upd, n = 0;
  ds_drift_t d; ds_drift_reset(&d);
  while (1) {
    int ok = 1;
    for (int i = 0; i < DS_N && ok; i++) ok = scanf("%f", &w[i]) == 1;
    if (!ok || scanf("%f %f %d", &cur, &temp, &upd) != 3) break;
    float f[12], eh = ds_vib_features(w, f);
    f[10] = cur; f[11] = temp;
    ds_out_t o; ds_device_step(&d, f, upd, &o);
    for (int i = 0; i < 12; i++) printf("%.9g ", f[i]);
    printf("%.9g %.9g %.9g %.9g %d\n", eh, o.ae, o.z, o.drift, o.tier);
    n++;
  }
  return n ? 0 : 1;
}
