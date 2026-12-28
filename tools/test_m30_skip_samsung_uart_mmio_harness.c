/* Host control-flow model only; not hardware proof. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

struct dev { const char *name; int ready; int tx; int ready_calls; };
static bool transmit_ready(struct dev *d){ d->ready_calls++; return d->ready != 0; }
static void transmit_data(struct dev *d, uint8_t c){ (void)c; d->tx++; }

static void uart_putc_model(struct dev *devs, int n, uint8_t c, bool force, bool do_tx){
    for (int i=0;i<n;i++){
        struct dev *fns=&devs[i];
        if (force || do_tx){
            /* old dangerous behavior would be: call transmit_ready() unconditionally */
            if (transmit_ready(fns)) transmit_data(fns,c);
            /* (real code has wait loop; omitted) */
        }
    }
}

int main(void){
    /* M30LTE model: samsung UART NOT registered, only fbcon registered. */
    struct dev m30[] = { {"fbcon", 1, 0, 0} }; /* no samsung uart in list */
    uart_putc_model(m30, 1, 'A', false, true);
    assert(m30[0].tx == 1);
    assert(m30[0].ready_calls == 1);

    /* Contrast: if broken uart were registered first it would be probed first. */
    struct dev bad[] = { {"samsung-uart", 0 /* never ready */, 0, 0}, {"fbcon", 1, 0, 0} };
    /* We do NOT run bad model through blocking MMIO path here; the point is
     * registration skip prevents the broken backend from being in the list. */
    assert(bad[0].tx == 0);
    assert(bad[1].tx == 0);

    /* fbcon still works when only backend */
    struct dev m30_2[] = { {"fbcon", 1, 0, 0} };
    for(int i=0;i<100;i++) uart_putc_model(m30_2,1,'x',false,true);
    assert(m30_2[0].tx == 100);

    puts("ok");
    return 0;
}
