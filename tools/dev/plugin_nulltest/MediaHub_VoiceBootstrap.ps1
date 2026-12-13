# Voice bootstrap for Windows PowerShell 5.1. No Python required for policy check.
# Policy pins must be refreshed explicitly with the reviewed release inventory.
$script:MHBootstrapPythonName = 'MediaHub-Python-3.12.10-x64.zip'
$script:MHBootstrapPythonSha = 'e1f891ef60245148ab41593d7600a5430b6549a450d67329702bd700926902f8'
$script:MHBootstrapPythonUrl = 'https://github.com/Master0701/MediaHub_Tools/releases/download/mediahub-tools/MediaHub-Python-3.12.10-x64.zip'
$script:MHBootstrapPins = @'
{
  "MediaHub-Tools/tools/voice-piper/tool.json": "c0bf568758fac0f3cc8335ab817a07d328bd55858aa3e4577668f2e587cb7851",
  "MediaHub-Tools/tools/voice-wake/tool.json": "56d585a8a8e41c41daec8ff1e0e2f6b829e4c1a3c50dba809130a238222c56a2",
  "MediaHub-Tools/tools/voice-piper-cuda-addon/tool.json": "9581245ae72ce8b6a401932244f8cd8e8fbcc2ea23d0cfa0ab282efa2c992eba",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_tool_download.py": "db36664ff24ec2092bf4cd6405aceb9ea1e124812f2292f001974943f6bd6461",
  "MediaHub-AI-Node/tests/test_voice_tool_download.py": "10ba6cf758005ad5a181a892c6d6c36576b90c4d694416b343ff3c5433cc006b",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_runtime.py": "ee983dcf02f2b821f985e479b273e6698e7723cd265d64e1c1447fdb5ccaa418",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_lifecycle.py": "a5c782708c755e90cffcc175581c8142151c65a3db247d4322e1ab21119c0ab9",
  "MediaHub-AI-Node/windows_compute_node/plugins/installer.py": "ceae176179673a2499aaccd62828cd62628f39c2d8a887d6c2740a791fa627c1",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_tool_manager.py": "b98bc1852adebe6f595be60186fc499f2e17c78f1ddb2e385de88a67b6bcce3f",
  "MediaHub-Plugins/tools/dev/plugin_nulltest/MediaHub_VoiceRuntimeInputs.py": "9b74f6d10d22aefcc8ee75eb650c8485248cc6a8fda17186841bea5b30bc3b52",
  "MediaHub-Tools/tools/python-runtime/tool.json": "cae747e21fb39a3cda591629058c7bded1f65380b17c17e065d28b5b0ab0aec1",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_models.py": "c2091bb792dfdbbab6c66f4ddc42d299ccbb855ec825cca27a78ccc91559a503",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/python_runtime.py": "4517b68e9d201e4956f3dbef912f55e66f35da76ec6ca4d863fcbed9cb645e30",
  "MediaHub-Tools/tools/voice_models_catalog.json": "8512da3cde6358e2f0d2b5dce6112ae53a5f3d92fe7970e02f065b3baabc8f61",
  "MediaHub-Tools/licenses/voice-runtime/texts/e93716da6b9c0d5a4a1df60fe695b370f0695603d21f6f83f053e42cfc10caf7.txt": "e93716da6b9c0d5a4a1df60fe695b370f0695603d21f6f83f053e42cfc10caf7",
  "MediaHub-Tools/licenses/voice-runtime/texts/18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1.txt": "18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1",
  "MediaHub-Tools/licenses/voice-runtime/texts/3029ea34173e9fdc233ad315dc6b100bd1ea71f529b1c1af97664a272fdc55f5.txt": "3029ea34173e9fdc233ad315dc6b100bd1ea71f529b1c1af97664a272fdc55f5",
  "MediaHub-Tools/licenses/voice-runtime/texts/cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318.txt": "cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318",
  "MediaHub-Tools/licenses/voice-runtime/texts/0bef4ffb1855b65570304f2018c6d44e4bab97bd5df8716ecd7800014d717267.txt": "0bef4ffb1855b65570304f2018c6d44e4bab97bd5df8716ecd7800014d717267",
  "MediaHub-Tools/licenses/voice-runtime/texts/cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
  "MediaHub-Tools/licenses/voice-runtime/texts/4ac48f4117809f2734066150450f120b3bb110ac1d3b32170795e0560dbbc1f5.txt": "4ac48f4117809f2734066150450f120b3bb110ac1d3b32170795e0560dbbc1f5",
  "MediaHub-Tools/licenses/voice-runtime/texts/1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04.txt": "1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04",
  "MediaHub-Tools/licenses/voice-runtime/texts/42612911c1872c5e4b43f6ae0e8ee59467cd350332241cf72ce90640264fae6a.txt": "42612911c1872c5e4b43f6ae0e8ee59467cd350332241cf72ce90640264fae6a",
  "MediaHub-Tools/licenses/voice-runtime/texts/c26cae81da4508e5e249985777a33821f183223ebb74d7f8cfbf90fe7eef2fb7.txt": "c26cae81da4508e5e249985777a33821f183223ebb74d7f8cfbf90fe7eef2fb7",
  "MediaHub-Tools/licenses/voice-runtime/texts/811445f30147b8f0c9d444c9025fd528f9532c54b7b83f6e2368473dc91cfdf0.txt": "811445f30147b8f0c9d444c9025fd528f9532c54b7b83f6e2368473dc91cfdf0",
  "MediaHub-Tools/licenses/voice-runtime/texts/d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7.txt": "d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7",
  "MediaHub-Tools/licenses/voice-runtime/texts/b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a.txt": "b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a",
  "MediaHub-Tools/licenses/voice-runtime/texts/d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150.txt": "d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150",
  "MediaHub-Tools/licenses/voice-runtime/texts/14256cc3a2c9d32ac284da96b937feb44f72dd90bee2317ac3020166846ad99d.txt": "14256cc3a2c9d32ac284da96b937feb44f72dd90bee2317ac3020166846ad99d",
  "MediaHub-Tools/licenses/voice-runtime/texts/a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341.txt": "a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341",
  "MediaHub-Tools/licenses/voice-runtime/texts/8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af.txt": "8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af",
  "MediaHub-Tools/licenses/voice-runtime/texts/19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b.txt": "19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b",
  "MediaHub-Tools/licenses/voice-runtime/texts/cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e.txt": "cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e",
  "MediaHub-Tools/licenses/voice-runtime/texts/92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa.txt": "92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa",
  "MediaHub-Tools/licenses/voice-runtime/texts/41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f.txt": "41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f",
  "MediaHub-Tools/licenses/voice-runtime/texts/322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013.txt": "322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013",
  "MediaHub-Tools/licenses/voice-runtime/texts/28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59.txt": "28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59",
  "MediaHub-Tools/licenses/voice-runtime/texts/454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763.txt": "454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763",
  "MediaHub-Tools/licenses/voice-runtime/texts/aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0.txt": "aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0",
  "MediaHub-Tools/licenses/voice-runtime/texts/d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763.txt": "d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763",
  "MediaHub-Tools/licenses/voice-runtime/texts/b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919.txt": "b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919",
  "MediaHub-Tools/licenses/voice-runtime/texts/a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb.txt": "a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb",
  "MediaHub-Tools/licenses/voice-runtime/texts/585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41.txt": "585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41",
  "MediaHub-Tools/licenses/voice-runtime/texts/c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674.txt": "c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674",
  "MediaHub-Tools/licenses/voice-runtime/texts/fac5bb85f568b38fd8f3a6aea32737985841f23a1a43e9ce952f79474f883aa9.txt": "fac5bb85f568b38fd8f3a6aea32737985841f23a1a43e9ce952f79474f883aa9",
  "MediaHub-Tools/licenses/voice-runtime/texts/bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d.txt": "bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d",
  "MediaHub-Tools/licenses/voice-runtime/texts/c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4.txt": "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
  "MediaHub-Tools/licenses/voice-runtime/texts/cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48.txt": "cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48",
  "MediaHub-Tools/licenses/voice-runtime/texts/0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594.txt": "0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594",
  "MediaHub-Tools/licenses/voice-runtime/texts/b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5.txt": "b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5",
  "MediaHub-Tools/licenses/voice-runtime/texts/130a35b917df1951aefbf366120491d5124045a87ded123f20ded21521f4e3a2.txt": "130a35b917df1951aefbf366120491d5124045a87ded123f20ded21521f4e3a2",
  "MediaHub-Tools/licenses/voice-runtime/texts/1eace90552df4f5941b61a907e20e555e16483ae6127b650bef5a1a2af8102c0.txt": "1eace90552df4f5941b61a907e20e555e16483ae6127b650bef5a1a2af8102c0",
  "MediaHub-Tools/licenses/python-runtime/pip-LICENSE.txt": "634300a669d49aeae65b12c6c48c924c51a4cdf3d1ff086dc3456dc8bcaa2104",
  "MediaHub-Tools/licenses/voice-runtime/texts/5879d18846e4760288e88664bf0ca170af53a2009bbc41dc9bfd4b665dec51d4.txt": "5879d18846e4760288e88664bf0ca170af53a2009bbc41dc9bfd4b665dec51d4",
  "MediaHub-Tools/licenses/voice-runtime/texts/429c45e3376e96bc8fffc28c4f5804e712d97d0e92666bb40690df56c7bb4978.txt": "429c45e3376e96bc8fffc28c4f5804e712d97d0e92666bb40690df56c7bb4978",
  "MediaHub-Tools/licenses/voice-runtime/texts/7254cac291416e62aee3bfb48a707c42c6ca364c023d4c61cfd06d822d6ef80c.txt": "7254cac291416e62aee3bfb48a707c42c6ca364c023d4c61cfd06d822d6ef80c",
  "MediaHub-Tools/licenses/voice-runtime/texts/5f631fae467c82b8cd28fd1ec425c816895a35f9d94e36bee0e0164570e8e0f6.txt": "5f631fae467c82b8cd28fd1ec425c816895a35f9d94e36bee0e0164570e8e0f6",
  "MediaHub-Tools/licenses/voice-runtime/texts/800269e5ec080b8a869127dc9731a5799fc149c0078b3886c24292217c4bea2d.txt": "800269e5ec080b8a869127dc9731a5799fc149c0078b3886c24292217c4bea2d",
  "MediaHub-Tools/licenses/voice-runtime/texts/6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d.txt": "6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d",
  "MediaHub-Tools/licenses/voice-runtime/texts/c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80.txt": "c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80",
  "MediaHub-Tools/licenses/voice-runtime/texts/8fc4d8de61b40533023b16e64528d13371a2e9c68677df79ed5e93ba570471bd.txt": "8fc4d8de61b40533023b16e64528d13371a2e9c68677df79ed5e93ba570471bd",
  "MediaHub-Tools/licenses/voice-runtime/texts/09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b.txt": "09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b",
  "MediaHub-Tools/licenses/voice-runtime/texts/f5110972dedad2b4e9d314518daf3b7d72d6e02e499acd802181de6f74571dcc.txt": "f5110972dedad2b4e9d314518daf3b7d72d6e02e499acd802181de6f74571dcc",
  "MediaHub-Tools/licenses/voice-runtime/texts/014b1b1ad74cf00997f7081a1635c3c203cd70c08f39c13d9a39347fcd464979.txt": "014b1b1ad74cf00997f7081a1635c3c203cd70c08f39c13d9a39347fcd464979",
  "MediaHub-Tools/licenses/voice-runtime/texts/464569596b7e6162762669e4e4d1fe8d2618c03901ca7ba36e2603415fb6865d.txt": "464569596b7e6162762669e4e4d1fe8d2618c03901ca7ba36e2603415fb6865d",
  "MediaHub-Tools/licenses/voice-runtime/texts/8b2e8a4aa8a98ed811f17be2807b1eb90dcb021c1e5a0304d784d0a24f4ee907.txt": "8b2e8a4aa8a98ed811f17be2807b1eb90dcb021c1e5a0304d784d0a24f4ee907",
  "MediaHub-Tools/licenses/voice-runtime/texts/5e6d496ace27b9b277e2311f894c8100660e8c95ce909c1c1f1abb4702946415.txt": "5e6d496ace27b9b277e2311f894c8100660e8c95ce909c1c1f1abb4702946415",
  "MediaHub-Tools/licenses/voice-runtime/texts/c04661685cff9d8035fe1c4c3ab357e7f7633cafc06a73e9d90c3c5fede8a86a.txt": "c04661685cff9d8035fe1c4c3ab357e7f7633cafc06a73e9d90c3c5fede8a86a",
  "MediaHub-Tools/licenses/voice-runtime/texts/6cc2ed6e35b8f376ff3d8f86aeef4e0c34c2309bd6f4a0565936d577839ba023.txt": "6cc2ed6e35b8f376ff3d8f86aeef4e0c34c2309bd6f4a0565936d577839ba023",
  "MediaHub-Tools/licenses/voice-runtime/texts/2a6ebb495e26dd5f88cbc40c593733da6edb27b64936f70409cd5a1acafb1c32.txt": "2a6ebb495e26dd5f88cbc40c593733da6edb27b64936f70409cd5a1acafb1c32",
  "MediaHub-Tools/licenses/voice-runtime/texts/e4c4acc31e8287066d7c995d26e3ef902ca1977ee187b260b11c278366503811.txt": "e4c4acc31e8287066d7c995d26e3ef902ca1977ee187b260b11c278366503811",
  "MediaHub-Tools/licenses/voice-runtime/texts/f0f5c56b298ec9795df1199edc328a987242716d14a1bde6813112e22dc15f99.txt": "f0f5c56b298ec9795df1199edc328a987242716d14a1bde6813112e22dc15f99",
  "MediaHub-Tools/licenses/voice-runtime/texts/007bc30a58fa40a996e772047120de4eaf31f5110e4f9c3b5f93fcdfbe2eaca1.txt": "007bc30a58fa40a996e772047120de4eaf31f5110e4f9c3b5f93fcdfbe2eaca1",
  "MediaHub-Tools/licenses/voice-runtime/texts/82b1038521b0696c63c90b31ed4a0a2c9c4c16871c648b157b07ca44b6f18f8d.txt": "82b1038521b0696c63c90b31ed4a0a2c9c4c16871c648b157b07ca44b6f18f8d",
  "MediaHub-Tools/licenses/voice-runtime/texts/07a5e9819f727b4986ad2829c7a29a6320d42575f720eb24d71b7fef573a0286.txt": "07a5e9819f727b4986ad2829c7a29a6320d42575f720eb24d71b7fef573a0286",
  "MediaHub-Tools/licenses/voice-runtime/texts/ecd5f3320c3064582c4ebd53e413d8cd3ee5bb85f039e4137a3e9d3497a43cd4.txt": "ecd5f3320c3064582c4ebd53e413d8cd3ee5bb85f039e4137a3e9d3497a43cd4",
  "MediaHub-Tools/licenses/voice-runtime/texts/fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de.txt": "fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de",
  "MediaHub-Tools/licenses/voice-runtime/texts/130e3a64d5fdd5d096a752694634a7d9df284469de86e5732100268041e3d686.txt": "130e3a64d5fdd5d096a752694634a7d9df284469de86e5732100268041e3d686",
  "MediaHub-Tools/licenses/voice-runtime/catalog.json": "9e6b6f0c30a730c9c19c58ae268a497c08994f9867cbd6cdd566f75603c45b5a",
  "MediaHub-Tools/licenses/voice-runtime/texts/ad6f5853fba0ca0d159d0f58d49ae49830c2f8c93f7a92648b9ce90adb4c6ccd.txt": "ad6f5853fba0ca0d159d0f58d49ae49830c2f8c93f7a92648b9ce90adb4c6ccd",
  "MediaHub-Tools/licenses/voice-runtime/texts/49cf79bdb35734b52fe6203013b3bd759f81e998cd32aa2c65c51db9a88c61d2.txt": "49cf79bdb35734b52fe6203013b3bd759f81e998cd32aa2c65c51db9a88c61d2",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_install_control.py": "c10780fc43c62872ca31e1f16f381d8db457dae2a6f9f7c8a41e7681de143442",
  "MediaHub-Plugins/ai_node_plugins/voice_assistant/mediahub_voice_core/reviewed_assets.py": "931fd0ca65b69f28b6d7240f1b7dffeffd49f680b5b2ff18a511d62ffe90f5df",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_private_registration.py": "67a027f8fa48f2dc24d9686cbd5764687bad8ea69c86e6cecf7ac4801bb55b24",
  "MediaHub-AI-Node/windows_compute_node/plugins/loader.py": "93844fbb769fe1922c7f4b4a710208dda8065db253485f2b0b21dfd5acd701a2",
  "MediaHub-AI-Node/windows_compute_node/runtime_support/voice_model_groups.py": "0c00bdd186468ef56cd06a759b4e992b225c2a46f7641f45553fa73ff0297190",
  "MediaHub-Plugins/ai_node_plugins/voice_assistant/plugin.py": "5ec31aa3d8dc7952f241bb8e308b793df4d6f97079567c53716bffefa747ad99",
  "MediaHub-Plugins/ai_node_plugins/voice_assistant/mediahub_voice_core/piper_lifecycle.py": "21266d95678b93752df6432334795addd3b1ca0d17ac7f5e710fe9e43c668324",
  "MediaHub-AI-Node/windows_compute_node/tray/voice_settings_window.py": "c61cfdf4d180ecff1806cd4a8c82d73d7990719053bfae5781de7528a59fd787",
  "MediaHub-Plugins/ai_node_plugins/voice_assistant/mediahub_voice_core/piper_node_cuda.py": "fd6166c12cad949fdc4a32b43258c96c218ada8ad7f6262890d52adb0bb6da22"
}
'@
$script:MHBootstrapPins = $script:MHBootstrapPins | ConvertFrom-Json
function Assert-MHBootstrapPlain([string]$Path) {
    $p = [IO.Path]::GetFullPath($Path)
    while ($p) {
        if (Test-Path -LiteralPath $p) {
            $i = Get-Item -LiteralPath $p -Force -ErrorAction Stop
            if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Bootstrap: linked path: $p" }
        }
        $parent = Split-Path -Path $p -Parent
        if (-not $parent -or $parent -eq $p) { break }
        $p = $parent
    }
}
function Assert-MHBootstrapHash([string]$Path,[string]$Sha) {
    Assert-MHBootstrapPlain $Path
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Bootstrap source missing: $Path" }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Sha) { throw "Bootstrap pin mismatch; review required: $Path" }
}
function Get-MHBootstrapPlan([string]$Base,[ValidateSet('cpu','gpu','all')][string]$Mode) {
    # Full pinned policy inputs and license inventory, before touching network or test directory.
    foreach ($pin in $script:MHBootstrapPins.PSObject.Properties) {
        Assert-MHBootstrapHash (Join-Path $Base $pin.Name) ([string]$pin.Value)
    }
    $tools = Join-Path $Base 'MediaHub-Tools\tools'
    $py = Get-Content -LiteralPath (Join-Path $tools 'python-runtime\tool.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($py.package_name -cne $script:MHBootstrapPythonName -or $py.package_sha256 -cne $script:MHBootstrapPythonSha -or $py.python_version -cne '3.12.10' -or $py.architecture -cne 'x64' -or $py.platform -cne 'windows') { throw 'Bootstrap Python metadata mismatch.' }
    $ids = @('voice-piper','voice-wake'); if ($Mode -ne 'cpu') { $ids += 'voice-piper-cuda-addon' }
    $rows = @(); $blocked = @(); $bytes = [long]0
    foreach ($id in $ids) {
        $row = Get-Content -LiteralPath (Join-Path $tools "$id\tool.json") -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($row.id -cne $id) { throw 'Bootstrap runtime catalog mismatch.' }
        $rows += $row; $bytes += [long]$row.package_bytes
        if ($row.release_ready -isnot [bool] -or -not $row.release_ready -or $row.allow_download -isnot [bool] -or -not $row.allow_download -or $row.rights_review -cne 'APPROVED') { $blocked += $id }
    }
    $model = Get-Content -LiteralPath (Join-Path $tools 'voice_models_catalog.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($model.deployable -isnot [bool] -or -not $model.deployable -or $model.release_ready -isnot [bool] -or -not $model.release_ready) { $blocked += 'model-catalog' }
    $models = @{}; $modelBytes = [long]0
    foreach ($pack in $model.packages) {
        if ($pack.rights_review -cne 'APPROVED' -or $pack.allow_public_direct_download -isnot [bool] -or -not $pack.allow_public_direct_download) { $blocked += $pack.id }
        foreach ($file in $pack.files) {
            $key = "$($file.kind)/$($file.path)"
            if ($models.ContainsKey($key)) { throw 'Duplicate model key.' }
            $models[$key] = $file; $modelBytes += [long]$file.bytes
        }
    }
    if ($models.Count -ne 7) { throw 'Unexpected model inventory.' }
    [pscustomobject]@{mode=$Mode; runtime=[pscustomobject]@{packages=$rows;download_bytes=$bytes};sources=[pscustomobject]@{python=[pscustomobject]@{name=$script:MHBootstrapPythonName;sha256=$script:MHBootstrapPythonSha;url=$script:MHBootstrapPythonUrl};models=$models;model_bytes=$modelBytes};blocked=@($blocked);python_required_for_plan=$false;full_online_nulltest=$false;scope='voice_bootstrap_preflight'}
}
function Assert-MHBootstrapReady($Plan) {
    if (@($Plan.blocked).Count -gt 0) { throw ('Voice download blocked before network: ' + ($Plan.blocked -join ', ')) }
}
function Receive-MHBootstrapPython([string]$Destination) {
    Assert-MHBootstrapPlain $Destination
    if (Test-Path -LiteralPath $Destination) { throw 'Bootstrap archive already exists.' }
    $part = $Destination + '.part'
    if (Test-Path -LiteralPath $part) { throw 'Bootstrap partial archive already exists.' }
    $response = $null; $inputStream = $null; $outputStream = $null; $created = $false
    $oldTls = [Net.ServicePointManager]::SecurityProtocol
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $uri = [Uri]$script:MHBootstrapPythonUrl
        for ($hop=0; $hop -lt 6; $hop++) {
            if ($uri.Scheme -cne 'https' -or $uri.Port -ne 443 -or $uri.UserInfo -or $uri.Host -notin @('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com')) { throw 'Unexpected Python download redirect.' }
            $req = [Net.HttpWebRequest]::Create($uri); $req.AllowAutoRedirect = $false; $req.Timeout = 60000; $req.ReadWriteTimeout = 60000; $req.UserAgent = 'MediaHub-Voice-Bootstrap'
            $response = $req.GetResponse(); $status = [int]$response.StatusCode
            if ($status -in @(301,302,303,307,308)) {
                $location = $response.Headers['Location']; $response.Dispose(); $response = $null
                if (-not $location) { throw 'Missing redirect location.' }
                $uri = [Uri]::new($uri,$location)
                continue
            }
            if ($status -ne 200) { throw "Unexpected HTTP status $status" }
            break
        }
        if ($null -eq $response -or [int]$response.StatusCode -ne 200) { throw 'Python redirect limit.' }
        if ($response.ContentLength -gt 256MB) { throw 'Python download exceeds bound.' }
        $inputStream = $response.GetResponseStream()
        $outputStream = [IO.File]::Open($part,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None); $created=$true
        $buffer = New-Object byte[] 1048576; $count=[long]0
        while (($n=$inputStream.Read($buffer,0,$buffer.Length)) -gt 0) { $count += $n; if ($count -gt 256MB) { throw 'Python download exceeds bound.' }; $outputStream.Write($buffer,0,$n) }
        $outputStream.Dispose(); $outputStream=$null
        Assert-MHBootstrapHash $part $script:MHBootstrapPythonSha
        [IO.File]::Move($part,$Destination)
    } finally {
        if ($outputStream) { $outputStream.Dispose() }; if ($inputStream) { $inputStream.Dispose() }; if ($response) { $response.Dispose() }
        [Net.ServicePointManager]::SecurityProtocol = $oldTls
        if ($created -and (Test-Path -LiteralPath $part)) { Remove-Item -LiteralPath $part -Force -ErrorAction Stop }
    }
}
function Expand-MHBootstrapZip([string]$Archive,[string]$Target,[string]$ExpectedSha) {
    Assert-MHBootstrapHash $Archive $ExpectedSha
    Assert-MHBootstrapPlain $Target
    if (Test-Path -LiteralPath $Target) { throw 'Fresh Python extraction directory required.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Add-Type -AssemblyName System.IO.Compression
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive); $created=$false
    try {
        $seen=@{}; $entries=@(); $total=[long]0
        foreach ($entry in $zip.Entries) {
            $name=$entry.FullName.TrimEnd('/'); $parts=@($name -split '/')
            foreach ($part in $parts) {
                if (-not $part -or $part -in @('.','..') -or $part -match '[\\:<>"|?*\x00-\x1f]' -or $part -match '[ .]$' -or $part -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)') { throw "Unsafe Python ZIP path: $name" }
            }
            if ($seen.ContainsKey($name)) { throw 'Duplicate ZIP path.' }
            $attr=$entry.ExternalAttributes; $typ=($attr -shr 16) -band 0xF000
            if ($typ -notin @(0,0x8000,0x4000) -or ($attr -band 0x400)) { throw 'Special ZIP entry refused.' }
            $seen[$name]=$entry; $entries+=,$entry; $total += [long]$entry.Length
            if ($total -gt 2GB -or $seen.Count -gt 100000) { throw 'ZIP extraction bound exceeded.' }
        }
        $prefixes=@()
        foreach ($name in $seen.Keys) {
            if ($name -match '(^|/)python\.exe$') {
                $prefix=$name.Substring(0,$name.Length-'python.exe'.Length)
                if ($seen.ContainsKey($prefix+'python312.dll') -and $seen.ContainsKey($prefix+'Lib/venv/__init__.py')) { $prefixes+=,$prefix }
            }
        }
        if ($prefixes.Count -ne 1) { throw 'Unknown portable Python ZIP layout.' }
        $prefix=[string]$prefixes[0]
        [void][IO.Directory]::CreateDirectory($Target); $created=$true
        foreach ($entry in $entries) {
            if (-not $entry.FullName.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { continue }
            $suffix=$entry.FullName.Substring($prefix.Length).TrimEnd('/')
            if (-not $suffix) { continue }
            $dest=Join-Path $Target ($suffix.Replace('/','\')); Assert-MHBootstrapPlain $dest
            if ($entry.FullName.EndsWith('/')) { [void][IO.Directory]::CreateDirectory($dest); continue }
            [void][IO.Directory]::CreateDirectory((Split-Path -Path $dest -Parent))
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,$dest,$false)
            if ((Get-Item -LiteralPath $dest).Length -ne $entry.Length) { throw 'ZIP member size mismatch.' }
        }
        $exe=Join-Path $Target 'python.exe'
        if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Python executable missing.' }
        return $exe
    } catch {
        if ($created) { Remove-Item -LiteralPath $Target -Recurse -Force -ErrorAction Stop }
        throw
    } finally { $zip.Dispose() }
}
