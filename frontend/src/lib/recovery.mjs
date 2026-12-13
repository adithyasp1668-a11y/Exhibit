// Recovery deliberately has no start operation. Only read the case and follow its stream.
export function watchCase({ id, read, subscribe, snapshot, activity, connection,
  schedule = setTimeout, cancel = clearTimeout }) {
  const delays = [1000, 2000, 4000];
  let attempts = 0;
  let revision = 0;
  let timer;
  let close;
  let stopped = false;

  function detach() {
    revision++;
    cancel(timer);
    close?.();
    close = null;
  }

  function interrupted() {
    detach();
    const delay = delays[attempts++];
    if (!delay) {
      connection(false, "Live updates paused. Check the case status to resume.");
      return;
    }
    connection(false, "Connection interrupted. Checking the case again in " + delay / 1000 + "s.");
    timer = schedule(sync, delay);
  }

  async function sync() {
    if (stopped) return;
    detach();
    const token = revision;
    connection(false, "Checking the latest case status…");
    try {
      const data = await read(id);
      if (token !== revision) return;
      if (data.id !== id) throw new Error("Unexpected case");
      snapshot(data);
      if (data.status === "investigating") listen();
      else connection(false, null);
    } catch {
      if (token === revision) interrupted();
    }
  }

  function listen() {
    detach();
    const token = revision;
    connection(true, null);
    try {
      close = subscribe(id, event => {
        if (token !== revision) return;
        if (event.type === "complete" || event.type === "error") {
          sync();
        } else {
          activity(event);
        }
      }, () => {
        if (token === revision) interrupted();
      });
      // A silent socket may never emit an error. Recheck even without activity.
      timer = schedule(sync, 45000);
    } catch {
      interrupted();
    }
  }

  return {
    follow() { if (!stopped) listen(); },
    check() { attempts = 0; return sync(); },
    stop() { stopped = true; detach(); },
  };
}
