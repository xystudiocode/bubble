# ChangeLogs
## 0.6.0-experimental-4
### Highlights
- \[*New!*\] New `bubble.QUI`: The old version wouldn't run after building with Nuitka, but the new version, although it doesn't show syntax highlighting, can successfully solve the problem.

**`bubble.cards` update**:
- \[*New!*\] Smart Layout (Layout which can mount QWidget type) is used in `Card`、`PressableRow`.
- \[*New!*\] PressableRow add `qproperty-border_bottom_color` key to change the bottom border color.
- *create_expander_row*: Now, if allowed, the font color on the left layout will change when pressed.
- *GradientImage*: Move to `bubble.icon`.
- \[*fix*\]: QSS Style does not work in `Expander` and `ContentCard`.

**`bubble.color_manager` update**:
- \[*New!*\] `ColorOutputTypeEnum`, `color_convert` and `merge_alpha`:
- - `color_convert` inputs color and mode (choose from `ColorOutputTypeEnum.RGBAColormode, ColorOutputTypeEnum.HexColormode`)
- - `merge_alpha` inputs color, alpha and mode (mode choose from `ColorOutputTypeEnum.RGBAColormode, ColorOutputTypeEnum.QColorMode`)
- \[*New!*\] `divider_color`: To `PressableRow`\`s `ExpanderDivider.`

**`bubble.glasskit` update**:
- Now `bubble.glasskit.backdrop` renames to `bubble.glasskit.registry`.
- Remove QSS Mode for `FrostStyle`.
- Add support for solid color wallpaper.
- Add new power mode (after 24H2) checking, if is on, transparent style will be off.
- Remove Runtime Settings:
- - `respect_system_transparency`, `allow_capture`, `transition_ms`, `auto_energy_on_focus_loss`

- **`bubble.uiml`**: Now `ContentCard`, `Card`, `PressableRow`, `Window`, `Expander` in UIML use new mode (calculcate layout at `UIMLLayout.show()`), it will make debug easier.
- **`bubble.navigate`**: Remove `HighLightPanel` from `__all__`, now you should import it manually.

**UIML Update**:
- Use `__getattr__` to find the path, syntax: `object.layout.widget.resolve()`, **you must include `.resolve`**
- `set<Name>` in layout similar to widget.
- Change: A tuple will be treated as an argument passed into the function. If you want to pass a tuple, please enter `(('tuple1', 'tuple2'),)`

### Other Updates
**Library Update**: `bubble` updates to `0.6.0.dev4`, `uiml` requires `0.3.2a1`

**`bubble.glasskit` update**:
- Reduce memories
- Add FrostStyle input checking.
- Prettier Code.
- Fix bugs:
- - `GlassPanel.content_layout` does not work
- - When embedded in the host, losing focus won't automatically trigger power saving.
- - `GPU` runtime config not work
- - Function comment not as same as code.
- - `QThread` raise warnings when exiting app.
- - Global random number pollution.

- **`bubble.color_manager`**:`ColorModeManager.accent` returns `str`, comment write `QColor`.
- **`uiml`**: Some general raise error add full stack.

**Gallery Update**: 
- Add Settings Page.
- Old `Hello` Page renames to `Debug` Page.
- Remove code to `gallery.py`.
- \[*Preview*\] URL Link Protocol.
- \[*Preview*\] Widget Icons.

## 0.6.0-experimental-2
- *Fix bug*: Library `deprecated` not add to requires.

## 0.6.0-experimental-1
### Highlights
**New Widgets:**
- `bubble.cards.GradientImage`: A gradient HERO Background.
- `bubble.cards.GeneralCard`: A smaller Card, can be used in many place.
- `bubble.widgets.EllipsisLabel`: Auto add Ellipsis QLabel.
- `bubble.widgets.FlowGrid`: Virtual Grid Layout.

**New library** `bubble.search`: A cached searching library.
- *usage*: `bubble.search.search(items: list[dict[str, str | list[str]]], query: str, keys: list[str])`
- `items`: a input item.
- `query`: search input.
- `keys`: list items key.

**`bubble.color_manager`** New public API:
- `color_to_hex(color: QColor)`: QColor to HEX color.
- `color_to_rgba(color: QColor)`: QColor to RGBA color.
- `windows_is_dark`: Check if Windows is in dark mode.
- `windows_accent_color`: Get the windows Accent Color.

### Other updates
- *Code*: Prettier some code.
- *Library*: Update UIML to `>=0.3.1`, add `deprecated` library.
- *Gallery*: Some features or widgets move to the library.
- *`bubble.levelManager`*: Remove `__version__`

**New deprecated**:
- `bubble.styles`: It will remove in bubble 1.0.New version will add at the next version in `bubble.color_manager`.
- `bubble.uiWindow`: It will remove in bubble 1.0.We’re looking for a modern alternative.
- `bubble.glasskit.glass.GlassMenuBar | .GlassDialog`: We are evaluating whether it can be deleted. It won`t warn when codes run.
- `bubble.widgets.VScrollArea | .HScrollArea`: It will remove in bubble 1.0.Please set Scrool Bar Manually.