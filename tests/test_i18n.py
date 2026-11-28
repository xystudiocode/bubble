import json
import shutil
import uuid
from pathlib import Path

import pytest

from bubble import i18n as i18n_module
from bubble.i18n import get_lang, normalize_language


@pytest.fixture
def manager(monkeypatch):
    monkeypatch.setattr(i18n_module, "get_system_language", lambda: "zh_CN")
    i18n_module.i18nManager._instance = None
    instance = i18n_module.i18nManager()
    yield instance
    i18n_module.i18nManager._instance = None


@pytest.fixture
def temp_json_dir():
    # 使用工作区内的普通目录（tempfile.mkdtemp 的 0700 权限在受限沙箱中会被拒绝）。
    path = Path.cwd() / f".bubble-i18n-{uuid.uuid4().hex}"
    path.mkdir()
    yield path
    shutil.rmtree(path, ignore_errors=True)


class DummyTarget:
    def __init__(self):
        self.text = None

    def setText(self, value):
        self.text = value


def test_builtin_languages_and_langs(manager):
    assert manager.select_section == "system"
    assert manager.system_language == "zh_CN"
    assert manager.current_section == "cn"

    assert manager.langs.cn["system_menu.close"] == "关闭(C)"
    assert manager.langs["en"]["system_menu.close"] == "Close(C)"
    assert manager.langs.zh_CN is manager.langs.cn
    assert manager.langs.get("missing") is None
    assert "system_menu.close" in manager.langs.cn
    assert len(manager.langs.cn) > 0


def test_get_fallback_and_missing_warning(manager, capsys):
    manager.set("en", "only_en", "Only EN")
    manager.select_section = "cn"

    assert manager.get("only_en") == "Only EN"
    assert manager.get("missing.key") == ""
    err = capsys.readouterr().err
    assert "Missing translation" in err

    # default= 显式指定时返回调用方默认值
    assert manager.get("missing.key", default="fallback") == "fallback"


def test_set_creates_section_and_aliases(manager):
    manager.set("fr", "app.title", "Mon application")
    assert manager.langs.fr["app.title"] == "Mon application"
    assert manager.langs.fr.lang == "fr_FR"
    assert manager.get("app.title", section="fr") == "Mon application"

    manager.set("zh_CN", "app.save", "保存")
    # 已存在内置 cn，按语言匹配到同一个分区
    assert manager.langs.cn["app.save"] == "保存"


def test_add_from_json_dict_string_path_and_shorthand(manager, temp_json_dir):
    manager.add_from_json({
        "de": {
            "lang": "de_DE",
            "translations": {"app.title": "Meine App"},
        }
    })
    assert manager.langs.de["app.title"] == "Meine App"

    manager.add_from_json('{"es": {"lang": "es_ES", "app.title": "Mi app"}}')
    assert manager.langs.es["app.title"] == "Mi app"

    # name 是 lang 的同义字段；不应被当成翻译 id。
    manager.add_from_json({
        "it": {"name": "it_IT", "app.title": "La mia app"}
    })
    assert manager.langs.it.lang == "it_IT"
    assert "name" not in manager.langs.it

    path = temp_json_dir / "langs.json"
    path.write_text(json.dumps({
        "ja_JP": {"app.title": "マイアプリ"}
    }), encoding="utf-8")
    manager.add_from_json(path)
    assert manager.langs.ja_JP["app.title"] == "マイアプリ"
    assert manager.langs.ja_JP.lang == "ja_JP"

    with path.open(encoding="utf-8") as stream:
        manager.add_from_json(stream)
    assert manager.langs.ja_JP["app.title"] == "マイアプリ"


def test_add_from_json_merge_false(manager):
    manager.add_from_json({
        "fr": {"lang": "fr_FR", "a": "1", "b": "2"}
    })
    manager.add_from_json({"fr": {"a": "3"}}, merge=False)
    assert manager.langs.fr["a"] == "3"
    assert "b" not in manager.langs.fr


def test_builtin_keys_are_protected_and_import_is_atomic(manager):
    with pytest.raises(PermissionError):
        manager.set("cn", "system_menu.close", "X")
    assert manager.langs.cn["system_menu.close"] == "关闭(C)"

    with pytest.raises(PermissionError):
        manager.add_from_json({
            "fr": {"lang": "fr_FR", "ok": "ok"},
            "cn": {"translations": {"system_menu.close": "X"}},
        })
    # 原子性：排在前面的 fr 也不应被写入
    assert manager.langs.get("fr") is None

    with pytest.raises(PermissionError):
        manager.add_from_json({"cn": {"lang": "zh_TW"}})
    with pytest.raises(PermissionError):
        manager.add_from_json({"cn": {"demo.new": "x"}}, merge=False)

    # 内置分区可以追加新 id
    manager.set("cn", "demo.new", "新文本")
    assert manager.langs.cn["demo.new"] == "新文本"


def test_add_protect_global_and_section(manager):
    manager.set("cn", "app.name", "我的应用")
    manager.add_protect("app.name")

    with pytest.raises(PermissionError):
        manager.set("cn", "app.name", "改名")
    with pytest.raises(PermissionError):
        manager.set("en", "app.name", "My App")
    with pytest.raises(PermissionError):
        manager.add_from_json({"en": {"app.name": "My App"}})

    manager.set("fr", "app.only", "Seulement")
    manager.add_protect("app.only", section="fr")
    with pytest.raises(PermissionError):
        manager.set("fr", "app.only", "X")
    # 分区级保护不影响其他分区
    manager.set("en", "app.only", "Only")
    assert manager.langs.en["app.only"] == "Only"

    with pytest.raises(KeyError):
        manager.add_protect("does.not.exist")
    with pytest.raises(KeyError):
        manager.add_protect("does.not.exist", section="cn")


def test_reset_restores_builtin_and_keeps_protected(manager):
    manager.set("cn", "app.name", "我的应用")
    manager.add_protect("app.name")
    manager.set("cn", "temp.key", "temp")
    manager.add_from_json({
        "de": {"lang": "de_DE", "app.title": "Meine App"}
    })

    manager.reset()

    assert manager.langs.cn["app.name"] == "我的应用"
    assert "temp.key" not in manager.langs.cn
    assert "system_menu.close" in manager.langs.cn
    assert manager.langs.get("de") is None

    with pytest.raises(PermissionError):
        manager.set("cn", "app.name", "改名")


def test_reset_removes_forced_missing_section(manager):
    manager.add_from_json({"fr": {"lang": "fr_FR", "a": "1"}})
    manager.select_section = "fr"
    assert manager.current_section == "fr"
    manager.reset()
    assert manager.select_section == "system"
    assert manager.current_section == "cn"


def test_reset_keeps_protected_user_section(manager):
    manager.add_from_json({
        "fr": {"lang": "fr_FR", "a": "1", "b": "2"}
    })
    manager.add_protect("a", section="fr")
    manager.reset()

    assert manager.langs.fr["a"] == "1"
    assert "b" not in manager.langs.fr
    assert manager.langs.fr.lang == "fr_FR"


def test_merge_false_preserves_protected_keys(manager):
    manager.add_from_json({
        "fr": {"lang": "fr_FR", "a": "1", "b": "2"}
    })
    manager.add_protect("a", section="fr")
    manager.add_from_json({"fr": {"b": "3"}}, merge=False)

    assert manager.langs.fr["a"] == "1"
    assert manager.langs.fr["b"] == "3"


def test_set_protected_does_not_create_partial_section(manager):
    manager.set("cn", "app.name", "我的应用")
    manager.add_protect("app.name")

    with pytest.raises(PermissionError):
        manager.set("fr", "app.name", "Mon application")
    assert manager.langs.get("fr") is None


def test_unknown_select_falls_back_to_system(manager, capsys):
    manager.select_section = "does_not_exist"
    assert manager.select_section == "system"
    assert "Unknown section" in capsys.readouterr().err


def test_language_pack_attribute_and_data_copy(manager):
    manager.set("cn", "ok", "好")
    pack = manager.langs.cn
    assert pack.ok == "好"
    data = pack.data
    data["ok"] = "篡改"
    assert pack["ok"] == "好"


def test_section_changed_from_user(manager):
    events = []
    manager.section_changed.connect(events.append)

    manager.select_section = "en"
    assert events == [False]

    # 选同一个分区不应重复发信号
    manager.select_section = "en"
    assert events == [False]

    manager.select_section = "cn"
    assert events[-1] is False


def test_system_language_change_signal(manager, monkeypatch):
    manager.select_section = "system"
    events = []
    manager.section_changed.connect(events.append)

    monkeypatch.setattr(i18n_module, "get_system_language", lambda: "en_US")
    assert manager.refresh_system_language() is True
    assert events == [True]
    assert manager.current_section == "en"

    manager.select_section = "cn"
    events.clear()

    monkeypatch.setattr(i18n_module, "get_system_language", lambda: "ja_JP")
    assert manager.refresh_system_language() is False
    assert events == []
    assert manager.system_language == "ja_JP"


def test_bind_and_unbind(manager):
    target = DummyTarget()
    manager.bind(target, "system_menu.close")
    assert target.text == "关闭(C)"

    manager.select_section = "en"
    assert target.text == "Close(C)"

    manager.unbind(target)
    manager.select_section = "cn"
    assert target.text == "Close(C)"

    # set 后绑定也应立即刷新
    manager.set("cn", "demo.dynamic", "A")
    dynamic = DummyTarget()
    manager.bind(dynamic, "demo.dynamic")
    assert dynamic.text == "A"
    manager.set("cn", "demo.dynamic", "B")
    assert dynamic.text == "B"

    # 目标销毁后再次切换语言不应报错
    doomed = DummyTarget()
    manager.bind(doomed, "system_menu.close")
    del doomed
    manager.select_section = "en"


def test_bind_rejects_missing_setter(manager):
    with pytest.raises(TypeError):
        manager.bind(DummyTarget(), "system_menu.close", "setMissing")


def test_legacy_get_lang(manager):
    manager.select_section = "en"
    assert get_lang("system_menu.close") == "Close(C)"

    legacy = [
        {"lang_id": 0, "lang_package": {"x": "default"}},
        {"lang_id": 2, "lang_package": {"x": "chinese"}},
    ]
    assert get_lang("x", source=legacy, lang=2) == "chinese"
    assert get_lang("unknown", source=legacy, lang=2, default="d") == "d"


def test_normalize_language():
    assert normalize_language("zh-cn") == "zh_CN"
    assert normalize_language("en_US.UTF-8") == "en_US"
    assert normalize_language("ZH_Hans_CN") == "zh_Hans_CN"
    assert normalize_language("C") is None
    assert normalize_language("POSIX") is None
    assert normalize_language(None) is None
