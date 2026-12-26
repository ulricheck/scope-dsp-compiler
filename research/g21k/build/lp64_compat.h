/* SHARC Lab original (2026-12-26): force-included by build_native.sh (route 1).
 * Supplies prototypes the K&R-era g21k sources call implicitly, so that no
 * pointer-returning function is truncated to int on LP64. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
char *get_version_number(void);
char *get_release_date(void);
char *get_release_number(void);
char *get_copyright_notice(void);
char *get_warranty_notice(void);
char *get_license_notice(void);
char *get_build_stamp(void);
