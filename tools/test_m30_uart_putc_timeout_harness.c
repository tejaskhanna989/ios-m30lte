/*
 * Host logic harness for the 0462 uart_putc_options_() timeout policy.
 * Models control flow only; DOES NOT prove Exynos UART register semantics,
 * mach_absolute_time behavior, or real interrupt/WFE behavior.
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

static uint64_t now_ms;
static uint64_t fake_now(void) { return now_ms; }
static void fake_advance_ms(uint64_t ms) { now_ms += ms; }

struct dev {
    const char *name;
    int ready_after_checks; /* <0 never, 0 ready immediately, else ready on Nth check */
    int checks;
    int tx;
    bool has_irq;
};

static bool transmit_ready(struct dev *d) {
    d->checks++;
    if (d->ready_after_checks < 0) return false;
    return d->checks > d->ready_after_checks;
}
static void transmit_data(struct dev *d, uint8_t c) { (void)c; d->tx++; }
static bool irq_available_and_ready(struct dev *d, bool poll) { return !poll && d->has_irq; }
static void serial_wait_for_interrupt(struct dev *d) { (void)d; fake_advance_ms(1); }
static void serial_poll(struct dev *d) { (void)d; fake_advance_ms(1); }

static void model_putc(struct dev *devs, int ndev, uint8_t c, bool poll, bool force,
                       bool uart_hibernation, bool serial_do_transmit)
{
    for (int i = 0; i < ndev; i++) {
        struct dev *fns = &devs[i];
        if (force || serial_do_transmit) {
            uint64_t deadline = 0;
            bool have_deadline = false;
            while (!transmit_ready(fns)) {
                if (!have_deadline) {
                    deadline = fake_now() + 5; /* 5ms model */
                    have_deadline = true;
                }
                if (fake_now() >= deadline) {
                    goto next_fns;
                }
                if (!uart_hibernation) {
                    if (irq_available_and_ready(fns, poll)) {
                        serial_wait_for_interrupt(fns);
                    } else {
                        serial_poll(fns);
                    }
                } else {
                    goto next_fns;
                }
            }
            transmit_data(fns, c);
        }
next_fns:
        ;
    }
}

int main(void) {
    { /* ready immediately */
        struct dev d[1] = {{"uart", 0, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 1, 'A', true, false, false, true);
        assert(d[0].tx == 1);
        assert(d[0].checks == 1);
    }
    { /* becomes ready after waiting */
        struct dev d[1] = {{"uart", 3, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 1, 'B', true, false, false, true);
        assert(d[0].tx == 1);
        assert(d[0].checks == 4);
    }
    { /* never becomes ready -> bounded, no tx */
        struct dev d[1] = {{"uart", -1, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 1, 'C', true, false, false, true);
        assert(d[0].tx == 0);
        assert(d[0].checks > 1);
        assert(now_ms >= 5);
    }
    { /* timeout does not block subsequent backend (M30: samsung-uart first, fbcon second) */
        struct dev d[2] = {{"samsung-uart", -1, 0, 0, false}, {"fbcon", 0, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 2, 'D', true, false, false, true);
        assert(d[0].tx == 0);
        assert(d[1].tx == 1);
        assert(d[1].checks == 1);
    }
    { /* interrupt-wait path (poll=false, has_irq) also bounded */
        struct dev d[1] = {{"uart", -1, 0, 0, true}};
        now_ms = 0;
        model_putc(d, 1, 'E', false, false, false, true);
        assert(d[0].tx == 0);
        assert(now_ms >= 5);
    }
    { /* forced output still bounded; next backend still receives */
        struct dev d[2] = {{"uart", -1, 0, 0, false}, {"fbcon", 0, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 2, 'P', true, true, false, false);
        assert(d[0].tx == 0);
        assert(d[1].tx == 1);
    }
    { /* hibernation path does not spin */
        struct dev d[1] = {{"uart", -1, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 1, 'H', true, false, true, true);
        assert(d[0].tx == 0);
        assert(d[0].checks == 1);
    }
    { /* transmit disabled and not forced => no attempt */
        struct dev d[1] = {{"uart", -1, 0, 0, false}};
        now_ms = 0;
        model_putc(d, 1, 'X', true, false, false, false);
        assert(d[0].tx == 0);
        assert(d[0].checks == 0);
    }
    puts("ok");
    return 0;
}
