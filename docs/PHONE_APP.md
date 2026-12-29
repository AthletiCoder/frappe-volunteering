# Sevamrita on a phone

The Home portal can be installed on Android and iPhone. The installed app is the
portal itself, opened without the browser bars, so it has the same screens, sign-in
and permissions as the website. There is no second copy to build or publish.

**Installing**

- Android: open the site in Chrome, then tap **Install** on Home or **Install app** in the menu.
- iPhone: open the site in Safari, tap Share, then **Add to Home Screen**.

**Updates**

Nothing is stored on the phone. Every page comes from the site, so updating the site
updates every phone. If the app was already open during an update, it moves to the new
version when the person returns to it or opens another page. It never reloads over
something they have typed.

**Parts**

- `public/brand/app.webmanifest`: name, icon and start page.
- `public/js/portal_worker.js`, served by `portal_app.service_worker`: shows a page
  when there is no connection. It must not store pages or data.
- `frontend/src/lib/portalApp.js` and `portalBuild.js`: installing, and moving to a new
  build. The live build is `portal_build` in the Home data.
- `frontend/src/lib/closeOnBack.js`: the phone's Back button closes an open menu or pop-up.
  Use it for any new pop-up that is not a `<dialog>` opened with `showModal`.
- `/volunteering/login`: the usual sign-in page at an address inside the app.

The app needs a connection. SF Tasks (`/sf-tasks`) is a separate app and is unchanged.
