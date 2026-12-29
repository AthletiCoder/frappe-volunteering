// When an open portal page should move to the build the site serves now.
const IDLE = 30 * 60 * 1000;

export const buildOf = (src) => String(src || "").split("?")[0].split("/").pop();
// A page reloads once for each new build, so servers part-way through an update cannot cause a loop.
export const isNewerBuild = (live, own, reloaded) => Boolean(live && own && live !== own && live !== reloaded);
// Coming back to the app: reload for a new build, or when the installed app was away long enough to be stale.
export const shouldReload = ({ newer, typed, installed, away }) => !typed && (newer || (installed && away >= IDLE));
export const isMissingFile = (error) => /dynamically imported module|importing a module script|unable to preload/i.test(error?.message || "");
