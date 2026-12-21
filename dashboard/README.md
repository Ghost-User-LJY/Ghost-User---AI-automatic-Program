# Ghost User Flutter

See the [project README](../README.md) for setup and verification.

- `lib/main.dart`: web dashboard entry point
- `lib/app.dart`: app root, theme mode, theme data
- `lib/theme/ghost_theme.dart`: color tokens and palette
- `lib/models/action_step.dart`: step helpers
- `lib/widgets/ai_click_marker.dart`: click marker widget
- `lib/dashboard/`: dashboard state mixins
  - `metrics.dart`: visited screen, remaining time, time saving and cost helpers
  - `dashboard.dart`: state class and part list
  - `dashboard_core.dart`: state fields, API request, shared helpers, common widgets
  - `dashboard_actions.dart`: test run and replay actions
  - `dashboard_dialogs.dart`: Gemini and device setup dialogs
  - `dashboard_shell.dart`: sidebar, top bar, page layout
  - `dashboard_overview.dart`: metrics, settings, test history
  - `dashboard_workspace.dart`: timeline, screen view, inspector
- `lib/demo.dart`: Android test fixture
