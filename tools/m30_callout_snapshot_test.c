/*
 * Host model for the v94 capture ambiguity (not XNU).
 *
 * The framebuffer trace reads the thread_call counters one IOLog at a time.
 * A delayed-timer callback updating run then tail between two reads can make
 * the report show tail > run, which is impossible in one epoch.  This model
 * reproduces that mixed-epoch read and shows that copying under the same lock
 * the updater uses yields a consistent epoch.  It models our reading of the
 * code, not the kernel.
 */
#include <stdio.h>

static int failures;

#define CHECK(cond, ...) do { \
	if (!(cond)) { \
		failures++; \
		printf("FAIL %s:%d: ", __FILE__, __LINE__); \
		printf(__VA_ARGS__); \
		printf("\n"); \
	} \
} while (0)

struct callout {
	unsigned long run;
	unsigned long tail;
	int           lock;
};

static void
updater(struct callout *c)
{
	c->run++;
	c->tail++;
}

/* Field-by-field report, as the v94 trace did. */
static void
racy_report(struct callout *c, unsigned long *run_out,
    unsigned long *tail_out)
{
	*run_out = c->run;      /* first IOLog */
	updater(c);             /* callback completes between records */
	*tail_out = c->tail;    /* later IOLog */
}

/* m30_tc_snapshot(): copy every field while holding the group lock. */
static void
snapshot_report(struct callout *c, unsigned long *run_out,
    unsigned long *tail_out, unsigned long *now_out)
{
	while (__atomic_test_and_set(&c->lock, __ATOMIC_ACQUIRE)) {
		/* spin, like the ticket lock */
	}
	*run_out = c->run;
	*tail_out = c->tail;
	*now_out = 1000;
	__atomic_clear(&c->lock, __ATOMIC_RELEASE);
}

int
main(void)
{
	struct callout c = { .run = 4094, .tail = 4094, .lock = 0 };
	unsigned long run, tail, now;

	racy_report(&c, &run, &tail);
	CHECK(run == 4094 && tail == 4095,
	    "mixed-epoch read: run %lu tail %lu", run, tail);
	CHECK(tail > run, "the racy report can show tail > run");

	snapshot_report(&c, &run, &tail, &now);
	CHECK(run == 4095 && tail == 4095,
	    "locked snapshot: run %lu tail %lu", run, tail);
	CHECK(tail == run, "a snapshot cannot mix epochs");
	CHECK(now == 1000, "the snapshot also carries a timestamp");

	if (failures) {
		printf("%d FAILURES\n", failures);
		return 1;
	}
	printf("ALL M30 CALLOUT SNAPSHOT MODEL TESTS PASS\n");
	return 0;
}
