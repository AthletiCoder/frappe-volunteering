# SF Tasks and SF testing

Version **0.7.0 / code 34** brings Time and leave in line with the January 2027 leave policy: earned and casual leave balances, the paid and unpaid split, warnings for more than 10 working days in a row, refused earned leave, and the updated Guide. Work logging, chat and trackers are unchanged. It needs the matching ERP backend.

Version **0.6.9 / code 33** adds native Work logs and Time and leave alongside chat. Use the navigation menu to switch sections; the app remembers the last section. Employees get a monthly work-log calendar, compact hour/minute entry and remaining leave balances. Reporting managers get separate My logs and Team review options. People centre includes the revised policy Guide, holidays and permission-scoped HR/payroll controls. Trackers support inserting and editing stages between existing stages. The signed SF Tasks APK still uses the fixed production HTTPS server; SF testing uses the local server. These features require the matching ERP backend, and building the APK does not deploy or publish it.

Version **0.6.0 / code 23** adds dark mode, subtasks, tracker comments, mentions/inbox, encrypted drafts and outgoing work, conversation/history search, and account-specific phone notification preferences. Use the Chats menu for **Appearance & notifications**, **My mentions**, **Search messages & work** and **Outbox**. Tracker comments are under **Comments**; add subtasks in the full-screen task editor. See [COLLABORATION_FEATURES_TEST_2026-11-08.md](COLLABORATION_FEATURES_TEST_2026-11-08.md) for validation and deployment scope. These changes are prepared locally; publishing the app and deploying its matching ERP backend remain separate actions.

Version **0.5.2 / code 22** adds tracker attachments: open a tracker → **Files → Add files**, or choose attachments in **Update progress**. File-only uploads leave progress unchanged. The native form supports multiple selections, removal, validation and safe retries. Files remain private to conversation members. The matching ERP backend is required for production tracker uploads. App publication and ERP deployment are separate. Physical tracker attachment checks passed on the Android 16 phone; see [PHONE_TRACKER_FILES_TEST_2026-11-08.md](PHONE_TRACKER_FILES_TEST_2026-11-08.md). See [TRACKER_FILES_TEST_2026-11-08.md](TRACKER_FILES_TEST_2026-11-08.md).

Version 0.5.1 adds the tracker dashboard/detail design, grouped due-reminder summaries and native FCM message alerts. The tracker and grouped-reminder flows were checked on the paired Android 16 phone on 7 November 2026; see [PHONE_TEST_2026-11-07.md](PHONE_TEST_2026-11-07.md). Real Firebase delivery, quiet foreground handling, duplicate protection, sign-out cleanup and normal process restart were verified on the paired phone on 8 November; see [FIREBASE_VERIFICATION_2026-11-08.md](FIREBASE_VERIFICATION_2026-11-08.md). See [FIREBASE_SETUP.md](FIREBASE_SETUP.md) for the separately approved production site configuration. Push stays disabled until a site is configured; no Firebase secrets or test data are embedded in either APK.

## Updates from Sevamrita ERP (0.6.7 and later)

Install the signed 0.6.7 APK over the existing app. **Check for updates** is available on the login screen, Chats menu and conversation menu. A manual check always refreshes the release information. When the installed version matches or exceeds the published version, the app shows **You're up to date**. A newer release offers **Open ERP downloads**, which opens the website in the phone's browser. The browser downloads the APK, and Android handles installation. Automatic checks run quietly at most once every six hours while foregrounding the app and show a banner when a newer release is available.

The public download page is `https://sevamrita.m.frappe.cloud/sf-tasks-download`. Its two manifests are served under `/assets/volunteering/android_updates/`, with separate `sf-tasks-update.json` and `sf-testing-update.json` files. The app validates the ERP HTTPS host, package, release version, minimum Android version, checksum format and versioned APK URL. An unavailable or invalid manifest produces an update-check error. Android checks the installed package and signing certificate during installation.

To prepare a release, increase both Android version fields, run the affected tests, and build the signed production and local testing variants. Then run the following from the repository root with JDK 17 configured.

```sh
python3 android/prepare_release.py \
  --tasks android/app/build/outputs/apk/release/app-release.apk \
  --testing android/app/build/outputs/apk/debug/app-debug.apk \
  --notes android/releases/0.6.7.md \
  --output volunteering/public/android_updates
```

The helper verifies both signatures, release metadata and production debuggability before preparing the APKs, checksums and manifests. Keep versioned APK filenames immutable and increment the version for each release. Commit the app source and release files together, then deploy the approved commit through Frappe Cloud to publish the downloads. Keep private signing keys and passwords in the existing ignored files.


Native Kotlin/Jetpack Compose client for Sevamrita's role-aware Home services. It has no `WebView`, browser bridge, Desk route, or embedded website. The existing website and its assets are unchanged by this Android project.

## Build

Open this `android/` directory in Android Studio and build the `app` module, or run:

```sh
./gradlew :app:assembleDebug
```

The APK is `app/build/outputs/apk/debug/app-debug.apk`. Android 8.0 (API 26) or newer is required. Debug builds can connect to a local bench on an emulator (`10.0.2.2:8001`) or a phone on the same Wi-Fi using the laptop's private IPv4 address. Release builds allow only the fixed HTTPS Production host.

The production app is **SF Tasks** (`org.sevamrita.mobile`): normal ERP email/password login, fixed HTTPS production ERP server, and no demo account selector or credentials. **SF testing** (`org.sevamrita.mobile.local`) is the separate local debug app. It keeps the demo dropdown plus manual login, editable laptop Wi-Fi address, and the same post-login chat/task/tracker screens. It upgrades the previous local APK in place.

Release signing reads the git-ignored `release-keystore.properties`, which references `signing/sf-tasks-release.jks`. Keep secure backups of both files: future production updates must use the same key. Neither file belongs in Git or in a public artifact. Without that private configuration Gradle produces an unsigned release; verify the signature before delivery. The testing APK uses the existing debug key.
Debug builds default to Local Wi-Fi / emulator. Choose Production on the sign-in screen only when you intentionally want to use live data. Local HTTP is debug-only and should be used on a trusted private network: credentials and session traffic are not TLS-protected there.

For a physical phone, keep the laptop's local Frappe server listening on port 8001, put phone and laptop on the same non-isolated Wi-Fi, and enter the laptop's Wi-Fi IPv4 address (for example `192.168.0.5`, without `http://` or a port) on the app sign-in screen. Test `http://<laptop-ip>:8001/api/method/ping` in the phone browser first. Allow inbound TCP 8001 in the laptop firewall if necessary. The app talks to the Frappe API; the phone never connects directly to MariaDB. If the laptop IP changes, update the sign-in field.

For an APK preconfigured for one laptop and restricted to local testing:

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug -PsevamritaLocalHost=192.168.0.5 -PsevamritaLocalOnly=true
```

This signed debug build installs separately as **SF testing** (`org.sevamrita.mobile.local`), prefills the laptop address and offers no production/staging option. The address remains editable if Wi-Fi assigns the laptop a new IP. For ordinary manual demos, explicitly serve `sevamrita.local`. Disposable automated or phone regression checks must explicitly select the isolated regression site instead, so they cannot modify the review database. It embeds no database password or API key. The local-only debug build includes the three fictional chat-demo credentials described below. Omitting the properties keeps normal emulator/debug behavior; release builds remain production-only.

The app asks for the same username and password as the portal. It stores only Frappe's session cookie, encrypted with an Android Keystore key, and retrieves a same-session CSRF token from `volunteering.volunteering.mobile_session.get_mobile_session`. This endpoint must be deployed on the selected server before the app can sign in there. No API key or elevated permission is created. Logging out deletes the local session.

In the local-only debug APK, the default login screen instead offers Ravi Menon, Arjun Sharma and Dev Patil in a dropdown. Selecting one and tapping **Sign in** submits that fixture's existing demo credentials through normal Frappe login; the user need not type a password. **Sign in with another account** retains manual login. Log out to switch demo users. The fixture list and credentials live only in `src/debug`; the release source set provides an empty implementation. The selector is unavailable for production or staging, and backend authentication and role checks are unchanged.

## Access and deployment

- **Web chat access** enables chat, collaboration work and related reminders on the web Home UI.
- **App chat access** enables SF Tasks and SF testing. It does not add collaboration to web Home.
- Give both roles for both interfaces. They share the same ERP records and retain workspace membership and item-sharing rules. App users and web users can participate in the same conversation.
- Administrator/System Manager do not implicitly receive chat access; assign the chosen role explicitly in System management → Users.
- The old combined **Chat access** role is retired. The migration moves existing grants (including role-profile entries) to App chat access and does not automatically grant web access. Existing chats/tasks/trackers remain unchanged.

Native requests use explicit `collaboration_mobile` endpoints, with App chat access checked server-side; the web endpoints require Web chat access. A submitted platform field or HTTP header cannot change the role required by an endpoint. Reminders use the app role. The new backend and role migration must be deployed before the 0.4.0 apps can use a remote site. Building an APK does not deploy the ERP backend.

## Current APK scope: chat, tasks and trackers

Version `0.4.1` adds explicit logout when global app access is revoked and rejects stale-session attachment downloads. It also includes the `0.4.0` changes below.

Version `0.4.0` separates and names the production/local apps, adds email/password visibility and a native forgot-password request through ERP's existing rate-limited reset endpoint, and introduces independent web/app chat roles. Production accepts existing ERP credentials only; local demo credentials are excluded from its release source set. The password-reset action sends a request only when explicitly tapped, and depends on the ERP site's outgoing email configuration.

Version `0.3.9-local` adds dotted milestone bars to both stage and status trackers: filled completed dots, a ring for the current position, and hollow upcoming dots. Lists show the current label and step count; detailed timelines retain stage assignees and configured weights. Status bars express configured order without inventing a percentage.

Routine foreground refreshes and chat prefetching no longer use the saving/busy state or display a moving sync bar. Task/tracker mutation responses update visible records immediately after the server confirms them; the remaining reads happen quietly. Drafts and scroll positions survive screen navigation. Private, per-user/per-server AES-GCM snapshots restore chat lists, personal work and up to 25 recently loaded screens across restarts, including reading cached content while disconnected. Logout removes snapshots, and current access checks prune revoked records. Since 0.6.0, unsent drafts are encrypted on disk, and eligible mutations are saved in an encrypted per-account/per-server Outbox before sending. Android can retry Waiting work when connectivity returns. Stale versions and permission or validation failures remain visible as Needs attention; cancel a rejected item and reopen its form to change the details. Conversation creation, membership/sharing changes and message editing/removal still require a live connection. Background changes are polled about every 15 seconds while viewing the app, rather than delivered through a realtime socket.

Version `0.3.8-local` groups My trackers by chat, with one heading and filtered count per chat instead of repeating the chat name on every card. Groups use the chat ID, so equally named chats stay separate; tracker order and whole-card opening are retained. Open/All/Completed/Failed filters are applied before grouping, avoiding empty headings. The local demo includes three additional groups (Talegaon School Support, Powai Health Camp, Hyderabad Volunteer Drive), each with three trackers. One completed venue tracker is intentionally hidden by the default Open filter. Ravi owns these groups, Arjun contributes, and Dev retains viewer access. The additive helper `collaboration_demo.add_group_examples` does not reset existing progress or recreate matching examples.

Version `0.3.7-local` fixes a successful-login regression: Android 14+ requires ACCESS_NETWORK_STATE for network-constrained JobScheduler work. This permission is now declared, and reminder startup/refresh errors are non-critical so they cannot clear a successful sign-in. A genuinely missing session returns to login rather than leaving a broken tracker screen. A chat without a loaded access payload shows Loading/Retry instead of incorrectly claiming viewing access. Unit checks cover the missing-permission contract and failed optional startup.

Collaboration browser tests now use `npm run test:e2e:collaboration` with `playwright.collaboration.config.ts`, localhost:8002, and the existing `sevamrita-regression-20261027.local` site. The test suite checks the server's isolated-site marker before creating any fixtures and refuses the review port/database. The general review-site regression config excludes this suite. The 12 previously generated QA workspaces were archived from the review database with an audit snapshot; real user entries were retained.

Version `0.3.6-local` adds a clear One person / Divide by stage assignment choice, with a contributing chat member for every stage. Task/tracker Share controls grant item-only View or Update access to another enabled Chat access user; creators and workspace Owners/Managers control sharing and revocation. Reporting hierarchy grants no automatic visibility. Shared work appears in My tasks / My trackers without exposing its chat or private attachments. Tracker creators also see trackers they assigned to others.

Tasks and trackers accept an optional reminder time. Date-only schedules use 09:00 in the portal's time zone; action/attention ranges remind each scheduled day, and distinct deadlines also remind. Native AlarmManager notifications survive app closure, and persisted JobScheduler work refreshes schedules approximately every 15 minutes when the server is reachable. Divided trackers remind the creator and the current stage's responsible person (the first stage before any stage is selected). Signed-out sessions and revoked-role syncs clear cached alarms; completed, archived and revoked items disappear at the next sync. Exact timing requires Android's precise-alarm permission. Notifications require Android notification permission; settings are exposed from the Chats overflow menu under Reminders. This is local scheduling plus periodic synchronisation, not an FCM push service, so changes made elsewhere while the phone is offline cannot cancel cached reminders until it reconnects. A timed task notification and its tap-to-task navigation were verified on the paired Android 16 phone on 3 November 2026; delivery across other Android versions and device power policies still needs review.

Version `0.3.5-local` uses compact task rows with an inline Open / In progress / Completed / Failed status menu, clearly labelled schedules and deadlines, and an overflow menu for editing, postponing, snoozing and history. Tracker lists have whole-row navigation to a single tracker, a compact header filter (Open by default), and a bottom-right create button in conversations and tracker details. Creation and configuration use a full-screen editor with safe Android/keyboard insets; newly created trackers open directly. My trackers can also show completed/failed records. Back returns to the preceding list with its scroll position retained.

Version `0.3.4-local` adds native progress trackers. Use the timeline icon in a conversation, **Trackers** in its menu, or **My trackers** from the top bar. Long-pressing a message offers **Create tracker** alongside **Create task**. Trackers support percentage, numeric/unit targets, weighted stages and custom statuses; creation/configuration, assignments, attention windows/deadlines, progress notes, explicit Open/Completed/Failed outcomes and dated history are available. Stage/status dropdowns and clickable timelines share the same unsaved selection. Progress snapshots are visible in chat and retain their recorded values when newer progress exists. Viewers can inspect trackers/history; configuration and progress actions follow the backend's workspace permissions. ERP menus remain hidden.

Version `0.3.3-local` adopts the compact chat-list and thread pattern from the Tasks_Blogging reference: circular avatars, latest-message previews, timestamps and unread badges; searchable/filterable conversations; and incoming/outgoing bubbles with date separators. The composer stays fixed above the keyboard. Long-press a message to reply, copy text, create a task, or edit/remove your own message. Linked tasks appear as compact chips. The chat header opens members/settings and conversation tasks. Switch user remains in the overflow menu, and the local demo-user dropdown is retained.

Version `0.3.2-local` opens directly to conversations. It exposes direct/group chats, workspace membership, private attachments, linked tasks and My tasks. ERP Home, Projects, Expenses, Advances, Accounts and Profile menus are absent. Calendar, Lists and Progress are also hidden in this focused APK. Those modules remain in the source and on the web; the Android launcher exposes only the chat/task interface and its attachment viewer.

System Back and the top Back arrow follow the same visited-screen history, including chat/task tabs and personal tasks. The first screen asks before exiting. Screen state is retained when returning from an attachment. Switch user signs out and resets navigation history.

The activity uses edge-to-edge with system-bar contrast following the selected Light, Dark or System app appearance. Header padding follows Android's reported safe-drawing top and side insets; Scaffold content consumes those insets and handles the keyboard and bottom system navigation area. Login and dialogs also respect safe drawing/keyboard insets. This follows the [Android inset guidance](https://developer.android.com/develop/ui/compose/system/insets-ui); it does not assume a fixed status-bar height or a particular phone model.

## Retained native modules

- Role-aware Home dashboard with active project cards, work items, drafts, and permitted action groups.
- Project catalogue and role-scoped project details, including financial data only when the backend authorizes it. Native project proposals and change requests support drafts, supporting-document upload with Basic/Financial visibility, submission, history, and assigned-manager review/edit/approve/return/reject.
- Own advances: list, detail, and new project-linked request.
- Own expense claims: list, detail/timeline, private receipt viewing, one-bill and multi-invoice submissions, returned-claim correction, and a combined generate-and-submit flow.
- Manager advance approval/rejection/escalation and expense receipt review or approval, including a native private-receipt PDF/image viewer.
- Employee profile and masked approved bank-account summary.
- Standalone GST/non-GST invoice preparation with on-screen volunteer and optional vendor signatures, saved suppliers, and separate PDF/Word exports.
- Accounts: Chart of Accounts, account ledgers and maintenance, project expense-account mapping, claim classification/reimbursement, advance disbursement/return, opening balances, donation registration, expense approval limits, bank-account review, and budget health.
- Other role-scoped Home features: bank-account submission, office addresses, team/advance freeze, fiscal years, HR employee management, and System user management/password-reset requests.

All authorization and validation remain in the existing Frappe services. Unsupported Home actions show a native explanation and cannot fall through to Desk or a browser. Actions whose Home URL points directly to `/desk/` are hidden from this app.

## Remaining parity and testing gaps

Work logs, work-from-home, leave and attendance requests now have native screens. Some administrative/volunteering reports and non-PDF/image supporting-document previews remain on the web/Desk side. Direct Desk actions are hidden, and unsupported Home routes show a native explanation. Full web/Desk feature parity is not claimed.

Before distributing beyond internal testing, exercise each role and permission path on a physical Android device against the local bench, including private receipts, signature invalidation, account posting, and file-picker flows. The chat/task/tracker build was visually tested on the paired Android 16 phone on 3 November 2026, including task status updates, tracker progress, quiet incoming updates, draft preservation and cached offline navigation. This does not verify the retained ERP modules on-device. The backend `mobile_session` endpoint must be deployed on any remote server selected in the app.
