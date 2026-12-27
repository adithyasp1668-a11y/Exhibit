/** The mistake in the page's checkout example: an update misspells the name of the service it calls.
    Change it here and it changes everywhere. It is an illustration. In the recorded run (S10) the
    update changed a port, 50051 to 50052, and checkout failed the same way. */
const START = "paym";
const END = "ts";
export const RIGHT_LETTERS = "en";
export const WRONG_LETTERS = "ne";

export const RIGHT_NAME = START + RIGHT_LETTERS + END;
export const WRONG_NAME = START + WRONG_LETTERS + END;
export { START as NAME_START, END as NAME_END };
