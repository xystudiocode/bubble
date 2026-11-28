"""``Backdrop`` / ``BackdropConfig``（玻璃配置仓库）回归测试。

约定：

* item 值一律是 :class:`FrostStyle`；
* ``getItem("bg")`` 按当前亮暗解析：当前模式后缀 → 另一模式后缀 → 无后缀
  item → ``normal`` 配置的同一条链；显式后缀（``"bg_dark"``）精确取；
* 兜底只发生在同名 kind 上（``bg`` 不会拿到 ``sidebar``）；
* 内置 ``normal`` / ``thin`` 可读写，``copyConfig`` 得到互不影响的深拷贝。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from bubble.glasskit import Backdrop, BackdropConfig, FrostStyle, backdrop


def _style(tint: str = "#000000") -> FrostStyle:
    return FrostStyle(tint=tint)


@pytest.fixture
def registry() -> Backdrop:
    """独立仓库：只有空的 ``normal`` 配置，避免污染全局 ``backdrop``。"""
    box = Backdrop(dark=True)
    box.normalConfig.addItem("bg_dark", _style("#111111"))
    box.normalConfig.addItem("bg_light", _style("#eeeeee"))
    box.normalConfig.addItem("sidebar_dark", _style("#222222"))
    box.normalConfig.addItem("sidebar_light", _style("#dddddd"))
    return box


# ---------------------------------------------------------------------------
# 亮暗与默认配置
# ---------------------------------------------------------------------------

def test_default_mode_is_dark(registry):
    assert registry.isDark() is True
    assert registry.mode == "dark"
    assert registry.defaultConfig is registry.getConfig("normal")


def test_set_dark_reports_change(registry):
    assert registry.setDark(False) is True
    assert registry.mode == "light"
    assert registry.setDark(False) is False
    assert registry.setDark(True) is True


def test_use_config_accepts_name_and_object(registry):
    thin = registry.addConfig("thin")
    assert registry.useConfig("thin") is thin
    assert registry.defaultConfig is thin
    assert registry.useConfig(registry.normalConfig) is registry.getConfig("normal")
    assert registry.defaultConfig.name == "normal"


def test_use_config_accepts_none(registry):
    """``useConfig(None)`` = 不用玻璃材质：默认配置变 None，材质回退 normal。"""
    thinner = registry.addConfig("thin")
    registry.useConfig(thinner)

    assert registry.useConfig(None) is None
    assert registry.defaultConfig is None
    assert registry.materialConfig is registry.normalConfig

    reasons = []
    registry.addListener(reasons.append)
    # 已经是 None：不再通知
    assert registry.useConfig(None) is None
    assert reasons == []

    assert registry.useConfig("normal") is registry.normalConfig
    assert registry.defaultConfig is registry.normalConfig
    assert reasons == ["config"]


def test_use_config_rejects_foreign_registry(registry):
    other = Backdrop()
    with pytest.raises(ValueError):
        registry.useConfig(other.normalConfig)


# ---------------------------------------------------------------------------
# 配置的增删查
# ---------------------------------------------------------------------------

def test_get_config_unknown_raises_keyerror(registry):
    with pytest.raises(KeyError):
        registry.getConfig("nope")


def test_unknown_attribute_raises_attribute_error(registry):
    with pytest.raises(AttributeError):
        registry.nope  # noqa: B018


def test_add_config_and_attribute_access(registry):
    config = registry.addConfig("acrylic")
    assert isinstance(config, BackdropConfig)
    assert config.name == "acrylic"
    assert config.owner is registry
    assert registry.acrylic is config
    assert registry.configs() == ("normal", "acrylic")
    with pytest.raises(ValueError):
        registry.addConfig("acrylic")


def test_copy_config_is_independent(registry):
    original = registry.normalConfig
    copy = registry.copyConfig("normal", "vivid")
    assert copy.name == "vivid"
    assert copy.itemNames() == original.itemNames()
    # 改副本 item：原配置不受影响
    copy.setItem("bg_dark", _style("#123456"))
    assert original.getItem("bg_dark").tint == "#111111"
    # 原地改副本里的 FrostStyle 字段：原配置的 FrostStyle 也不受影响
    copy.getItem("bg_light").tint = "#abcdef"
    assert original.getItem("bg_light").tint == "#eeeeee"
    # 删副本 item：原配置仍有
    copy.removeItem("sidebar_dark")
    assert original.hasItem("sidebar_dark")


def test_copy_config_errors(registry):
    with pytest.raises(KeyError):
        registry.copyConfig("nope", "x")
    with pytest.raises(ValueError):
        registry.copyConfig("normal", "normal")


# ---------------------------------------------------------------------------
# item 增删改
# ---------------------------------------------------------------------------

def test_add_item(registry):
    config = registry.addConfig("custom")
    style = _style("#101010")
    assert config.addItem("flyout_dark", style) is style
    assert config.getItem("flyout") is style
    with pytest.raises(ValueError):
        config.addItem("flyout_dark", _style())


def test_add_item_requires_frost_style(registry):
    config = registry.addConfig("custom")
    with pytest.raises(TypeError):
        config.addItem("flyout_dark", "#101010")


def test_set_item_upserts(registry):
    config = registry.addConfig("custom")
    config.setItem("bg_light", _style("#010101"))
    config.setItem("bg_light", _style("#020202"))
    assert config.getItem("bg_light").tint == "#020202"


def test_remove_item(registry):
    config = registry.addConfig("custom")
    config.addItem("bg_dark", _style())
    config.removeItem("bg_dark")
    assert config.hasItem("bg_dark") is False
    with pytest.raises(KeyError):
        config.removeItem("bg_dark")


def test_items_and_names_are_raw(registry):
    thin = registry.addConfig("thin")
    thin.addItem("bg_dark", _style("#333333"))
    assert thin.itemNames() == ("bg_dark",)
    items = thin.items()
    assert items == {"bg_dark": thin.getItem("bg_dark")}
    items.clear()  # 浅拷贝，不影响配置
    assert thin.itemNames() == ("bg_dark",)


# ---------------------------------------------------------------------------
# getItem 解析规则
# ---------------------------------------------------------------------------

def test_get_item_uses_current_mode(registry):
    thin = registry.addConfig("thin")
    thin.setItem("bg_dark", _style("#a1a1a1"))
    thin.setItem("bg_light", _style("#b1b1b1"))
    assert thin.getItem("bg").tint == "#a1a1a1"
    registry.setDark(False)
    assert thin.getItem("bg").tint == "#b1b1b1"


def test_get_item_falls_back_to_other_mode(registry):
    thin = registry.addConfig("thin")
    thin.setItem("bg_dark", _style("#a1a1a1"))
    # 只有 dark：亮色模式也用它
    registry.setDark(False)
    assert thin.getItem("bg").tint == "#a1a1a1"
    assert thin.getItem("bg_dark").tint == "#a1a1a1"


def test_get_item_falls_back_to_normal_same_kind(registry):
    thin = registry.addConfig("thin")  # 什么都不写
    assert thin.getItem("bg").tint == "#111111"        # normal 的 bg_dark
    assert thin.getItem("sidebar").tint == "#222222"   # normal 的 sidebar_dark
    # 绝不跨 kind：normal 的 sidebar 不会被当成 bg 用
    assert thin.getItem("bg") is not registry.normalConfig.getItem("sidebar")


def test_get_item_plain_item_wins_over_normal(registry):
    thin = registry.addConfig("thin")
    thin.setItem("bg", _style("#c1c1c1"))  # 无后缀 = 两种模式通用
    registry.setDark(True)
    assert thin.getItem("bg").tint == "#c1c1c1"
    registry.setDark(False)
    assert thin.getItem("bg").tint == "#c1c1c1"


def test_get_item_missing_raises_keyerror(registry):
    thin = registry.addConfig("thin")
    with pytest.raises(KeyError):
        thin.getItem("flyout")
    with pytest.raises(KeyError):
        registry.normalConfig.getItem("flyout")  # normal 自己也没有


def test_explicit_suffix_is_exact_and_falls_back_to_normal(registry):
    thin = registry.addConfig("thin")
    thin.setItem("bg_dark", _style("#a1a1a1"))
    # 精确：显式的 bg_light 在 thin 里没有 → 落到 normal 的 bg_light
    assert thin.getItem("bg_light").tint == "#eeeeee"
    # 显式的 bg_dark 在 thin 里有 → 用 thin 的
    assert thin.getItem("bg_dark").tint == "#a1a1a1"


def test_custom_item_falls_back_to_normal(registry):
    registry.normalConfig.addItem("flyout_dark", _style("#2e2e2e"))
    registry.normalConfig.addItem("flyout_light", _style("#f3f3f3"))
    thin = registry.addConfig("thin")
    assert thin.getItem("flyout").tint == "#2e2e2e"
    registry.setDark(False)
    assert thin.getItem("flyout").tint == "#f3f3f3"


# ---------------------------------------------------------------------------
# 监听器
# ---------------------------------------------------------------------------

def test_listener_receives_reasons_and_unsubscribes(registry):
    reasons = []
    unsubscribe = registry.addListener(reasons.append)

    registry.setDark(False)
    registry.normalConfig.setItem("bg_dark", _style())
    registry.addConfig("other")
    registry.useConfig("other")
    assert reasons == ["theme", "item", "registry", "config"]

    unsubscribe()
    registry.setDark(True)
    assert reasons == ["theme", "item", "registry", "config"]


# ---------------------------------------------------------------------------
# 内置 registry
# ---------------------------------------------------------------------------

def test_builtin_configs(backdrop_reset):
    assert backdrop.configs()[:2] == ("normal", "thin")
    assert backdrop.defaultConfig is backdrop.normal
    assert backdrop.isDark() is True
    assert set(backdrop.normal.itemNames()) >= {
        "bg_dark", "bg_light", "sidebar_dark", "sidebar_light",
        "flyout_dark", "flyout_light",
        "flyout_fold_dark", "flyout_fold_light",
    }
    # thin 只写 bg / sidebar，flyout 靠回退
    assert backdrop.thin.itemNames() == (
        "bg_dark", "bg_light", "sidebar_dark", "sidebar_light")
    assert backdrop.thin.getItem("flyout") is backdrop.normal.getItem("flyout_dark")


@pytest.fixture
def backdrop_reset():
    """全局 ``backdrop`` 测试前后恢复默认配置与亮暗，避免污染其它用例。"""
    original_default = backdrop.defaultConfig
    original_dark = backdrop.isDark()
    try:
        yield backdrop
    finally:
        backdrop.useConfig(original_default)
        backdrop.setDark(original_dark)
