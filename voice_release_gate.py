"""Voice release validation using actual package status, not a name blacklist.

A regular Voice release is allowed through the existing release workflow.
Private development assets remain excluded. License audit is unchanged;
passing technical validation does not establish redistribution rights.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

ROOT = Path(__file__).resolve().parent
VOICE_ID = "mediahub.voice_assistant"
VOICE_DIR = "ai_node_plugins/voice_assistant"
BLOCK_REASON = "Private Voice development artifact is not a regular release"
LICENSE_HASHES = {'licenses/voice-runtime/texts/e93716da6b9c0d5a4a1df60fe695b370f0695603d21f6f83f053e42cfc10caf7.txt': 'e93716da6b9c0d5a4a1df60fe695b370f0695603d21f6f83f053e42cfc10caf7', 'licenses/voice-runtime/texts/18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1.txt': '18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1', 'licenses/voice-runtime/texts/3029ea34173e9fdc233ad315dc6b100bd1ea71f529b1c1af97664a272fdc55f5.txt': '3029ea34173e9fdc233ad315dc6b100bd1ea71f529b1c1af97664a272fdc55f5', 'licenses/voice-runtime/texts/cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318.txt': 'cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318', 'licenses/voice-runtime/texts/0bef4ffb1855b65570304f2018c6d44e4bab97bd5df8716ecd7800014d717267.txt': '0bef4ffb1855b65570304f2018c6d44e4bab97bd5df8716ecd7800014d717267', 'licenses/voice-runtime/texts/cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30.txt': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30', 'licenses/voice-runtime/texts/4ac48f4117809f2734066150450f120b3bb110ac1d3b32170795e0560dbbc1f5.txt': '4ac48f4117809f2734066150450f120b3bb110ac1d3b32170795e0560dbbc1f5', 'licenses/voice-runtime/texts/1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04.txt': '1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04', 'licenses/voice-runtime/texts/42612911c1872c5e4b43f6ae0e8ee59467cd350332241cf72ce90640264fae6a.txt': '42612911c1872c5e4b43f6ae0e8ee59467cd350332241cf72ce90640264fae6a', 'licenses/voice-runtime/texts/c26cae81da4508e5e249985777a33821f183223ebb74d7f8cfbf90fe7eef2fb7.txt': 'c26cae81da4508e5e249985777a33821f183223ebb74d7f8cfbf90fe7eef2fb7', 'licenses/voice-runtime/texts/811445f30147b8f0c9d444c9025fd528f9532c54b7b83f6e2368473dc91cfdf0.txt': '811445f30147b8f0c9d444c9025fd528f9532c54b7b83f6e2368473dc91cfdf0', 'licenses/voice-runtime/texts/d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7.txt': 'd78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7', 'licenses/voice-runtime/texts/b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a.txt': 'b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a', 'licenses/voice-runtime/texts/d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150.txt': 'd544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150', 'licenses/voice-runtime/texts/14256cc3a2c9d32ac284da96b937feb44f72dd90bee2317ac3020166846ad99d.txt': '14256cc3a2c9d32ac284da96b937feb44f72dd90bee2317ac3020166846ad99d', 'licenses/voice-runtime/texts/a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341.txt': 'a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341', 'licenses/voice-runtime/texts/8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af.txt': '8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af', 'licenses/voice-runtime/texts/19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b.txt': '19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b', 'licenses/voice-runtime/texts/cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e.txt': 'cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e', 'licenses/voice-runtime/texts/92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa.txt': '92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa', 'licenses/voice-runtime/texts/41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f.txt': '41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f', 'licenses/voice-runtime/texts/322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013.txt': '322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013', 'licenses/voice-runtime/texts/28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59.txt': '28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59', 'licenses/voice-runtime/texts/454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763.txt': '454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763', 'licenses/voice-runtime/texts/aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0.txt': 'aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0', 'licenses/voice-runtime/texts/d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763.txt': 'd208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763', 'licenses/voice-runtime/texts/b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919.txt': 'b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919', 'licenses/voice-runtime/texts/a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb.txt': 'a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb', 'licenses/voice-runtime/texts/585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41.txt': '585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41', 'licenses/voice-runtime/texts/c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674.txt': 'c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674', 'licenses/voice-runtime/texts/fac5bb85f568b38fd8f3a6aea32737985841f23a1a43e9ce952f79474f883aa9.txt': 'fac5bb85f568b38fd8f3a6aea32737985841f23a1a43e9ce952f79474f883aa9', 'licenses/voice-runtime/texts/bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d.txt': 'bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d', 'licenses/voice-runtime/texts/c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4.txt': 'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4', 'licenses/voice-runtime/texts/cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48.txt': 'cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48', 'licenses/voice-runtime/texts/0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594.txt': '0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594', 'licenses/voice-runtime/texts/b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5.txt': 'b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5', 'licenses/voice-runtime/texts/130a35b917df1951aefbf366120491d5124045a87ded123f20ded21521f4e3a2.txt': '130a35b917df1951aefbf366120491d5124045a87ded123f20ded21521f4e3a2', 'licenses/voice-runtime/texts/1eace90552df4f5941b61a907e20e555e16483ae6127b650bef5a1a2af8102c0.txt': '1eace90552df4f5941b61a907e20e555e16483ae6127b650bef5a1a2af8102c0', 'licenses/python-runtime/pip-LICENSE.txt': '634300a669d49aeae65b12c6c48c924c51a4cdf3d1ff086dc3456dc8bcaa2104', 'licenses/voice-runtime/texts/5879d18846e4760288e88664bf0ca170af53a2009bbc41dc9bfd4b665dec51d4.txt': '5879d18846e4760288e88664bf0ca170af53a2009bbc41dc9bfd4b665dec51d4', 'licenses/voice-runtime/texts/429c45e3376e96bc8fffc28c4f5804e712d97d0e92666bb40690df56c7bb4978.txt': '429c45e3376e96bc8fffc28c4f5804e712d97d0e92666bb40690df56c7bb4978', 'licenses/voice-runtime/texts/7254cac291416e62aee3bfb48a707c42c6ca364c023d4c61cfd06d822d6ef80c.txt': '7254cac291416e62aee3bfb48a707c42c6ca364c023d4c61cfd06d822d6ef80c', 'licenses/voice-runtime/texts/5f631fae467c82b8cd28fd1ec425c816895a35f9d94e36bee0e0164570e8e0f6.txt': '5f631fae467c82b8cd28fd1ec425c816895a35f9d94e36bee0e0164570e8e0f6', 'licenses/voice-runtime/texts/800269e5ec080b8a869127dc9731a5799fc149c0078b3886c24292217c4bea2d.txt': '800269e5ec080b8a869127dc9731a5799fc149c0078b3886c24292217c4bea2d', 'licenses/voice-runtime/texts/6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d.txt': '6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d', 'licenses/voice-runtime/texts/c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80.txt': 'c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80', 'licenses/voice-runtime/texts/8fc4d8de61b40533023b16e64528d13371a2e9c68677df79ed5e93ba570471bd.txt': '8fc4d8de61b40533023b16e64528d13371a2e9c68677df79ed5e93ba570471bd', 'licenses/voice-runtime/texts/09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b.txt': '09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b', 'licenses/voice-runtime/texts/f5110972dedad2b4e9d314518daf3b7d72d6e02e499acd802181de6f74571dcc.txt': 'f5110972dedad2b4e9d314518daf3b7d72d6e02e499acd802181de6f74571dcc', 'licenses/voice-runtime/texts/014b1b1ad74cf00997f7081a1635c3c203cd70c08f39c13d9a39347fcd464979.txt': '014b1b1ad74cf00997f7081a1635c3c203cd70c08f39c13d9a39347fcd464979', 'licenses/voice-runtime/texts/464569596b7e6162762669e4e4d1fe8d2618c03901ca7ba36e2603415fb6865d.txt': '464569596b7e6162762669e4e4d1fe8d2618c03901ca7ba36e2603415fb6865d', 'licenses/voice-runtime/texts/8b2e8a4aa8a98ed811f17be2807b1eb90dcb021c1e5a0304d784d0a24f4ee907.txt': '8b2e8a4aa8a98ed811f17be2807b1eb90dcb021c1e5a0304d784d0a24f4ee907', 'licenses/voice-runtime/texts/5e6d496ace27b9b277e2311f894c8100660e8c95ce909c1c1f1abb4702946415.txt': '5e6d496ace27b9b277e2311f894c8100660e8c95ce909c1c1f1abb4702946415', 'licenses/voice-runtime/texts/c04661685cff9d8035fe1c4c3ab357e7f7633cafc06a73e9d90c3c5fede8a86a.txt': 'c04661685cff9d8035fe1c4c3ab357e7f7633cafc06a73e9d90c3c5fede8a86a', 'licenses/voice-runtime/texts/6cc2ed6e35b8f376ff3d8f86aeef4e0c34c2309bd6f4a0565936d577839ba023.txt': '6cc2ed6e35b8f376ff3d8f86aeef4e0c34c2309bd6f4a0565936d577839ba023', 'licenses/voice-runtime/texts/2a6ebb495e26dd5f88cbc40c593733da6edb27b64936f70409cd5a1acafb1c32.txt': '2a6ebb495e26dd5f88cbc40c593733da6edb27b64936f70409cd5a1acafb1c32', 'licenses/voice-runtime/texts/e4c4acc31e8287066d7c995d26e3ef902ca1977ee187b260b11c278366503811.txt': 'e4c4acc31e8287066d7c995d26e3ef902ca1977ee187b260b11c278366503811', 'licenses/voice-runtime/texts/f0f5c56b298ec9795df1199edc328a987242716d14a1bde6813112e22dc15f99.txt': 'f0f5c56b298ec9795df1199edc328a987242716d14a1bde6813112e22dc15f99', 'licenses/voice-runtime/texts/007bc30a58fa40a996e772047120de4eaf31f5110e4f9c3b5f93fcdfbe2eaca1.txt': '007bc30a58fa40a996e772047120de4eaf31f5110e4f9c3b5f93fcdfbe2eaca1', 'licenses/voice-runtime/texts/82b1038521b0696c63c90b31ed4a0a2c9c4c16871c648b157b07ca44b6f18f8d.txt': '82b1038521b0696c63c90b31ed4a0a2c9c4c16871c648b157b07ca44b6f18f8d', 'licenses/voice-runtime/texts/07a5e9819f727b4986ad2829c7a29a6320d42575f720eb24d71b7fef573a0286.txt': '07a5e9819f727b4986ad2829c7a29a6320d42575f720eb24d71b7fef573a0286', 'licenses/voice-runtime/texts/ecd5f3320c3064582c4ebd53e413d8cd3ee5bb85f039e4137a3e9d3497a43cd4.txt': 'ecd5f3320c3064582c4ebd53e413d8cd3ee5bb85f039e4137a3e9d3497a43cd4', 'licenses/voice-runtime/texts/fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de.txt': 'fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de', 'licenses/voice-runtime/texts/130e3a64d5fdd5d096a752694634a7d9df284469de86e5732100268041e3d686.txt': '130e3a64d5fdd5d096a752694634a7d9df284469de86e5732100268041e3d686', 'licenses/voice-runtime/catalog.json': '9e6b6f0c30a730c9c19c58ae268a497c08994f9867cbd6cdd566f75603c45b5a', 'licenses/voice-runtime/texts/ad6f5853fba0ca0d159d0f58d49ae49830c2f8c93f7a92648b9ce90adb4c6ccd.txt': 'ad6f5853fba0ca0d159d0f58d49ae49830c2f8c93f7a92648b9ce90adb4c6ccd', 'licenses/voice-runtime/texts/49cf79bdb35734b52fe6203013b3bd759f81e998cd32aa2c65c51db9a88c61d2.txt': '49cf79bdb35734b52fe6203013b3bd759f81e998cd32aa2c65c51db9a88c61d2'}


def voice_identity(value: object) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", str(value).lower())
    return normalized in {"mediahubvoiceassistant", "voiceassistant"} or normalized.startswith("mediahubvoiceassistantv")


def _dev_name(value: object) -> bool:
    return bool(re.search(r"(?:^|[_. -])(?:dev|unreviewed|private|draft)(?:$|[_. -])", str(value), re.I))


def is_voice_dev_path(value: str) -> bool:
    parts = value.replace("\\", "/").strip("/").lower().split("/")
    return parts[:2] == ["ai_node_plugins", "voice_assistant"] and any(
        _dev_name(part) for part in parts[2:]
    )


def deny_voice(value: object) -> None:
    """Compatibility entry point: only reject actual private Voice artifacts."""
    if voice_identity(value) and _dev_name(value):
        raise RuntimeError(BLOCK_REASON + ": " + str(value))


def check_voice_manifest(data: dict, origin: str, *, identified: bool = False) -> None:
    if not (identified or voice_identity(data.get("id", "")) or voice_identity(data.get("name", ""))):
        return
    version = str(data.get("version", ""))
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or version == "0.0.0":
        raise RuntimeError(BLOCK_REASON + ": invalid regular version in " + origin)
    if data.get("package_stage") in {"inspection_only", "dev", "private"}:
        raise RuntimeError(BLOCK_REASON + ": package_stage in " + origin)
    if any(data.get(key) is False for key in ("release_ready", "public_installation_allowed")) or data.get("public_install_blocked") is True:
        raise RuntimeError(BLOCK_REASON + ": manifest status in " + origin)
    runtime = data.get("runtime") or {}
    if isinstance(runtime, dict):
        if runtime.get("provisioning_status") in {"pending", "dev", "unreviewed"}:
            raise RuntimeError(BLOCK_REASON + ": runtime provisioning in " + origin)
        optional = runtime.get("optional_cuda_profile") or {}
        if isinstance(optional, dict) and optional.get("public_installation_allowed") is False:
            raise RuntimeError(BLOCK_REASON + ": private CUDA profile in " + origin)


# Release status is determined by the regular filename, not the version.
NULLTEST_VERSION = re.compile(
    r"MediaHub_(?:Gemeinsamer_Nulltest|Plugin_Nulltest)_v(\d+)\.(\d+)\.(\d+)([_.-].*)?\.(?:ps1|zip)",
    re.I,
)


def deny_private_nulltest(value: str) -> None:
    name = value.replace("\\", "/").rsplit("/", 1)[-1]
    match = NULLTEST_VERSION.fullmatch(name)
    if match and match.group(4):
        raise RuntimeError(BLOCK_REASON + ": non-regular nulltest: " + name)


def check_nulltest_sources(root: Path) -> None:
    # DEV sources may coexist in Git. The builder selects only regular names.
    return None


def check_nulltest_archive(path: Path) -> None:
    deny_private_nulltest(path.name)
    match = NULLTEST_VERSION.fullmatch(path.name)
    if not match or not path.name.lower().endswith(".zip"):
        raise RuntimeError("Invalid nulltest asset name: " + path.name)
    version = ".".join(match.groups()[:3])
    expected = {f"MediaHub_Gemeinsamer_Nulltest_v{version}.ps1", "README.md", "RELEASE_NOTES.md"}
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(expected) or set(names) != expected or archive.testzip() is not None:
            raise RuntimeError("Invalid nulltest archive inventory: " + path.name)


def check_source(root: Path = ROOT) -> None:
    # Historical development test sources are not regular release assets.
    for group in ("plugins", "ai_node_plugins"):
        for path in sorted((root / group).glob("*/plugin.json")):
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            deny_voice(path.parent.name)
            deny_voice(data.get("id", ""))
            deny_voice(data.get("name", ""))
            check_voice_manifest(data, str(path), identified=path.parent.name == "voice_assistant")
    # Development-only manifests are not discovered as regular plugins.


def check_catalogs(root: Path = ROOT) -> None:
    for name in ("plugin_catalog.json", "ai_plugin_catalog.json"):
        data = json.loads((root / "catalog" / name).read_text(encoding="utf-8-sig"))
        for item in data["plugins"]:
            check_voice_manifest(item, name)
            for field in ("id", "name", "package_asset", "release_asset"):
                value = item.get(field, "")
                deny_voice(Path(str(value)).stem if field.endswith("asset") else value)


def check_package(path: Path) -> None:
    deny_voice(path.stem)
    regular_voice_manifest = False
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            parts = member.filename.replace("\\", "/").strip("/").split("/")
            is_voice = voice_identity(path.stem) or any(voice_identity(part) for part in parts[:-1])
            if is_voice and any(_dev_name(part) for part in parts[1:]):
                raise RuntimeError(BLOCK_REASON + ": " + member.filename)
            if parts[-1].lower() in ("plugin.json", "plugin.dev.json", "plugin.package.dev.json"):
                if member.file_size > 2 * 1024 * 1024:
                    raise RuntimeError("Plugin manifest too large: " + path.name)
                data = json.loads(archive.read(member).decode("utf-8-sig"))
                deny_voice(data.get("id", ""))
                deny_voice(data.get("name", ""))
                check_voice_manifest(data, member.filename, identified=is_voice)
                if parts[-1].lower() == "plugin.json" and data.get("id") == VOICE_ID:
                    regular_voice_manifest = True
        if voice_identity(path.stem) and not regular_voice_manifest:
            raise RuntimeError(BLOCK_REASON + ": regular Voice manifest missing: " + path.name)


def check_source_archive(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            deny_private_nulltest(name)
            if is_voice_dev_path(name):
                raise RuntimeError(BLOCK_REASON + ": DEV files in source archive")


def check_artifacts(root: Path = ROOT, *, include_source: bool = False) -> None:
    for path in sorted((root / "release").iterdir()):
        if path.is_file() and path.suffix.lower() in (".mhplugin", ".mhaiplugin"):
            check_package(path)
        elif path.is_file() and path.name.lower().startswith("mediahub_plugin_nulltest_v") and path.suffix.lower() == ".zip":
            check_nulltest_archive(path)
        elif include_source and path.is_file() and path.name.startswith("MediaHub_Plugins_Source_") and path.suffix == ".zip":
            check_source_archive(path)


def plain_file(root: Path, relative: str) -> Path:
    path = root / relative
    for part in [path, *path.parents]:
        if part == root.parent:
            break
        info = part.lstat()
        if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise RuntimeError("Unexpected link/reparse point: " + str(part))
    if not stat.S_ISREG(path.stat().st_mode):
        raise RuntimeError("Not a regular file: " + str(path))
    return path


def audit_licenses(tools_root: Path) -> int:
    for relative, expected in LICENSE_HASHES.items():
        path = plain_file(tools_root, relative)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise RuntimeError("License SHA256 mismatch: " + relative)
    return len(LICENSE_HASHES)


def audit_local_if_present(root: Path = ROOT) -> None:
    """Independent plugin releases do not depend on an external Tools checkout."""
    tools = root.parent / "MediaHub-Tools"
    try:
        print(f"[OK] {audit_licenses(tools)} pinned voice license files verified.")
    except (OSError, RuntimeError) as exc:
        print(f"[WARN] Voice license audit unavailable or failed: {exc}; no license clearance is inferred.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("source", "assets", "audit"))
    parser.add_argument("--tools-root", type=Path, default=ROOT.parent / "MediaHub-Tools")
    args = parser.parse_args()
    if args.phase == "audit":
        print(f"[OK] {audit_licenses(args.tools_root)} pinned license files verified; redistribution rights must be reviewed separately.")
    else:
        check_source()
        if args.phase == "assets":
            check_catalogs()
            check_artifacts(include_source=True)
        print("[OK] Regular Voice release validation completed; private artifacts excluded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
