// A partner acknowledgement can disappear after a successful local commit.
export function interruptNext() { sessionStorage.setItem("harbor.dropAck", "1"); }
export async function acknowledgePublication(requestId) {
  if (!requestId) throw Error("A publication request ID is required");
  if (sessionStorage.getItem("harbor.dropAck")) {
    sessionStorage.removeItem("harbor.dropAck");
    throw Error("Publication acknowledgement lost");
  }
  return { requestId };
}
