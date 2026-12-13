/* Host-side real arithmetic for solution probes. Inputs are bounded postfix data. */
#include <mpfr.h>
#include <stdlib.h>
#include <string.h>

static int evaluate(mpfr_t result, const char *input) {
    if (input == NULL || strlen(input) > 16384) return 0;
    char buffer[16385];
    strcpy(buffer, input);
    mpfr_t stack[64];
    size_t count = 0;
    int ok = 1;
    for (char *token = buffer, *next; token; token = next) {
        next = strchr(token, ' ');
        if (next != NULL) *next++ = '\0';
        if (!strcmp(token, "exp") || !strcmp(token, "log")) {
            if (count < 1) { ok = 0; break; }
            mpfr_ptr a = stack[count-1];
            if (!strcmp(token, "exp")) mpfr_exp(a, a, MPFR_RNDN);
            else mpfr_log(a, a, MPFR_RNDN);
        } else if (strlen(token) == 1 && strchr("+*/^", token[0])) {
            if (count < 2) { ok = 0; break; }
            mpfr_ptr a = stack[count-2], b = stack[count-1];
            switch (token[0]) {
                case '+': mpfr_add(a,a,b,MPFR_RNDN); break;
                case '*': mpfr_mul(a,a,b,MPFR_RNDN); break;
                case '/': mpfr_div(a,a,b,MPFR_RNDN); break;
                case '^': mpfr_pow(a,a,b,MPFR_RNDN); break;
            }
            mpfr_clear(b);
            count--;
        } else {
            if (count == 64) { ok = 0; break; }
            mpfr_init2(stack[count], 192);
            count++;
            if (mpfr_set_str(stack[count-1],token,10,MPFR_RNDN)) { ok = 0; break; }
        }
        if (!mpfr_number_p(stack[count-1])) { ok = 0; break; }
    }
    if (count != 1) ok = 0;
    if (ok) mpfr_set(result,stack[0],MPFR_RNDN);
    for (size_t i = 0; i < count; ++i) mpfr_clear(stack[i]);
    return ok;
}

int symcore_probe_close(const char *left, const char *right) {
    mpfr_t a, b, tolerance;
    mpfr_inits2(192,a,b,tolerance,(mpfr_ptr)0);
    int ok = evaluate(a,left) && evaluate(b,right);
    if (ok) {
        mpfr_sub(a,a,b,MPFR_RNDN);
        mpfr_abs(a,a,MPFR_RNDN);
        mpfr_set_str(tolerance,"1e-30",10,MPFR_RNDN);
        ok = mpfr_less_p(a,tolerance);
    }
    mpfr_clears(a,b,tolerance,(mpfr_ptr)0);
    return ok;
}
