"""Private standalone Voice runtime test kit; no public distribution or build of binaries."""
import ast, hashlib, json, os, re, stat, zipfile
from pathlib import Path

CANDIDATE_SHA = "a6abb78c0bd6c1b967a793910faa4ba204b7bfc4c0fa72d5338e04fcb8103833"
CANDIDATE_NAME = "MediaHub_VoiceAssistant_v0.1.0-dev.mhaiplugin"
CUDA_ARCHIVE_SHA = "f96d66f42d70a308e26f626047190194ef249e488f9e33ea2a8e89d3f3d74bbe"
HELPERS = "MediaHub-Plugins/tools/dev/plugin_nulltest/"
SOURCE_PINS = {'MediaHub-Tools/tools/voice-piper/tool.json': 'c0bf568758fac0f3cc8335ab817a07d328bd55858aa3e4577668f2e587cb7851', 'MediaHub-Tools/tools/voice-wake/tool.json': '56d585a8a8e41c41daec8ff1e0e2f6b829e4c1a3c50dba809130a238222c56a2', 'MediaHub-Tools/tools/voice-piper-cuda-addon/tool.json': '9581245ae72ce8b6a401932244f8cd8e8fbcc2ea23d0cfa0ab282efa2c992eba', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_tool_download.py': 'db36664ff24ec2092bf4cd6405aceb9ea1e124812f2292f001974943f6bd6461', 'MediaHub-AI-Node/tests/test_voice_tool_download.py': '10ba6cf758005ad5a181a892c6d6c36576b90c4d694416b343ff3c5433cc006b', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_runtime.py': 'ee983dcf02f2b821f985e479b273e6698e7723cd265d64e1c1447fdb5ccaa418', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_lifecycle.py': 'a5c782708c755e90cffcc175581c8142151c65a3db247d4322e1ab21119c0ab9', 'MediaHub-AI-Node/windows_compute_node/plugins/installer.py': 'ceae176179673a2499aaccd62828cd62628f39c2d8a887d6c2740a791fa627c1', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_tool_manager.py': 'b98bc1852adebe6f595be60186fc499f2e17c78f1ddb2e385de88a67b6bcce3f', 'MediaHub-Plugins/tools/dev/plugin_nulltest/MediaHub_VoiceRuntimeInputs.py': '9b74f6d10d22aefcc8ee75eb650c8485248cc6a8fda17186841bea5b30bc3b52', 'MediaHub-Tools/tools/python-runtime/tool.json': 'cae747e21fb39a3cda591629058c7bded1f65380b17c17e065d28b5b0ab0aec1', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_models.py': 'c2091bb792dfdbbab6c66f4ddc42d299ccbb855ec825cca27a78ccc91559a503', 'MediaHub-AI-Node/windows_compute_node/runtime_support/python_runtime.py': '4517b68e9d201e4956f3dbef912f55e66f35da76ec6ca4d863fcbed9cb645e30', 'MediaHub-Tools/tools/voice_models_catalog.json': '8512da3cde6358e2f0d2b5dce6112ae53a5f3d92fe7970e02f065b3baabc8f61', 'MediaHub-Tools/licenses/voice-runtime/texts/e93716da6b9c0d5a4a1df60fe695b370f0695603d21f6f83f053e42cfc10caf7.txt': 'e93716da6b9c0d5a4a1df60fe695b370f0695603d21f6f83f053e42cfc10caf7', 'MediaHub-Tools/licenses/voice-runtime/texts/18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1.txt': '18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1', 'MediaHub-Tools/licenses/voice-runtime/texts/3029ea34173e9fdc233ad315dc6b100bd1ea71f529b1c1af97664a272fdc55f5.txt': '3029ea34173e9fdc233ad315dc6b100bd1ea71f529b1c1af97664a272fdc55f5', 'MediaHub-Tools/licenses/voice-runtime/texts/cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318.txt': 'cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318', 'MediaHub-Tools/licenses/voice-runtime/texts/0bef4ffb1855b65570304f2018c6d44e4bab97bd5df8716ecd7800014d717267.txt': '0bef4ffb1855b65570304f2018c6d44e4bab97bd5df8716ecd7800014d717267', 'MediaHub-Tools/licenses/voice-runtime/texts/cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30.txt': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30', 'MediaHub-Tools/licenses/voice-runtime/texts/4ac48f4117809f2734066150450f120b3bb110ac1d3b32170795e0560dbbc1f5.txt': '4ac48f4117809f2734066150450f120b3bb110ac1d3b32170795e0560dbbc1f5', 'MediaHub-Tools/licenses/voice-runtime/texts/1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04.txt': '1a9a4f0e3d479a27240ddd59a9137a66ab4a0f9dfdc8ca6188cc0bfd85187f04', 'MediaHub-Tools/licenses/voice-runtime/texts/42612911c1872c5e4b43f6ae0e8ee59467cd350332241cf72ce90640264fae6a.txt': '42612911c1872c5e4b43f6ae0e8ee59467cd350332241cf72ce90640264fae6a', 'MediaHub-Tools/licenses/voice-runtime/texts/c26cae81da4508e5e249985777a33821f183223ebb74d7f8cfbf90fe7eef2fb7.txt': 'c26cae81da4508e5e249985777a33821f183223ebb74d7f8cfbf90fe7eef2fb7', 'MediaHub-Tools/licenses/voice-runtime/texts/811445f30147b8f0c9d444c9025fd528f9532c54b7b83f6e2368473dc91cfdf0.txt': '811445f30147b8f0c9d444c9025fd528f9532c54b7b83f6e2368473dc91cfdf0', 'MediaHub-Tools/licenses/voice-runtime/texts/d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7.txt': 'd78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7', 'MediaHub-Tools/licenses/voice-runtime/texts/b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a.txt': 'b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a', 'MediaHub-Tools/licenses/voice-runtime/texts/d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150.txt': 'd544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150', 'MediaHub-Tools/licenses/voice-runtime/texts/14256cc3a2c9d32ac284da96b937feb44f72dd90bee2317ac3020166846ad99d.txt': '14256cc3a2c9d32ac284da96b937feb44f72dd90bee2317ac3020166846ad99d', 'MediaHub-Tools/licenses/voice-runtime/texts/a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341.txt': 'a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341', 'MediaHub-Tools/licenses/voice-runtime/texts/8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af.txt': '8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af', 'MediaHub-Tools/licenses/voice-runtime/texts/19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b.txt': '19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b', 'MediaHub-Tools/licenses/voice-runtime/texts/cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e.txt': 'cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e', 'MediaHub-Tools/licenses/voice-runtime/texts/92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa.txt': '92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa', 'MediaHub-Tools/licenses/voice-runtime/texts/41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f.txt': '41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f', 'MediaHub-Tools/licenses/voice-runtime/texts/322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013.txt': '322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013', 'MediaHub-Tools/licenses/voice-runtime/texts/28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59.txt': '28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59', 'MediaHub-Tools/licenses/voice-runtime/texts/454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763.txt': '454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763', 'MediaHub-Tools/licenses/voice-runtime/texts/aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0.txt': 'aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0', 'MediaHub-Tools/licenses/voice-runtime/texts/d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763.txt': 'd208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763', 'MediaHub-Tools/licenses/voice-runtime/texts/b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919.txt': 'b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919', 'MediaHub-Tools/licenses/voice-runtime/texts/a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb.txt': 'a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb', 'MediaHub-Tools/licenses/voice-runtime/texts/585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41.txt': '585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41', 'MediaHub-Tools/licenses/voice-runtime/texts/c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674.txt': 'c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674', 'MediaHub-Tools/licenses/voice-runtime/texts/fac5bb85f568b38fd8f3a6aea32737985841f23a1a43e9ce952f79474f883aa9.txt': 'fac5bb85f568b38fd8f3a6aea32737985841f23a1a43e9ce952f79474f883aa9', 'MediaHub-Tools/licenses/voice-runtime/texts/bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d.txt': 'bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d', 'MediaHub-Tools/licenses/voice-runtime/texts/c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4.txt': 'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4', 'MediaHub-Tools/licenses/voice-runtime/texts/cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48.txt': 'cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48', 'MediaHub-Tools/licenses/voice-runtime/texts/0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594.txt': '0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594', 'MediaHub-Tools/licenses/voice-runtime/texts/b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5.txt': 'b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5', 'MediaHub-Tools/licenses/voice-runtime/texts/130a35b917df1951aefbf366120491d5124045a87ded123f20ded21521f4e3a2.txt': '130a35b917df1951aefbf366120491d5124045a87ded123f20ded21521f4e3a2', 'MediaHub-Tools/licenses/voice-runtime/texts/1eace90552df4f5941b61a907e20e555e16483ae6127b650bef5a1a2af8102c0.txt': '1eace90552df4f5941b61a907e20e555e16483ae6127b650bef5a1a2af8102c0', 'MediaHub-Tools/licenses/python-runtime/pip-LICENSE.txt': '634300a669d49aeae65b12c6c48c924c51a4cdf3d1ff086dc3456dc8bcaa2104', 'MediaHub-Tools/licenses/voice-runtime/texts/5879d18846e4760288e88664bf0ca170af53a2009bbc41dc9bfd4b665dec51d4.txt': '5879d18846e4760288e88664bf0ca170af53a2009bbc41dc9bfd4b665dec51d4', 'MediaHub-Tools/licenses/voice-runtime/texts/429c45e3376e96bc8fffc28c4f5804e712d97d0e92666bb40690df56c7bb4978.txt': '429c45e3376e96bc8fffc28c4f5804e712d97d0e92666bb40690df56c7bb4978', 'MediaHub-Tools/licenses/voice-runtime/texts/7254cac291416e62aee3bfb48a707c42c6ca364c023d4c61cfd06d822d6ef80c.txt': '7254cac291416e62aee3bfb48a707c42c6ca364c023d4c61cfd06d822d6ef80c', 'MediaHub-Tools/licenses/voice-runtime/texts/5f631fae467c82b8cd28fd1ec425c816895a35f9d94e36bee0e0164570e8e0f6.txt': '5f631fae467c82b8cd28fd1ec425c816895a35f9d94e36bee0e0164570e8e0f6', 'MediaHub-Tools/licenses/voice-runtime/texts/800269e5ec080b8a869127dc9731a5799fc149c0078b3886c24292217c4bea2d.txt': '800269e5ec080b8a869127dc9731a5799fc149c0078b3886c24292217c4bea2d', 'MediaHub-Tools/licenses/voice-runtime/texts/6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d.txt': '6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d', 'MediaHub-Tools/licenses/voice-runtime/texts/c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80.txt': 'c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80', 'MediaHub-Tools/licenses/voice-runtime/texts/8fc4d8de61b40533023b16e64528d13371a2e9c68677df79ed5e93ba570471bd.txt': '8fc4d8de61b40533023b16e64528d13371a2e9c68677df79ed5e93ba570471bd', 'MediaHub-Tools/licenses/voice-runtime/texts/09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b.txt': '09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b', 'MediaHub-Tools/licenses/voice-runtime/texts/f5110972dedad2b4e9d314518daf3b7d72d6e02e499acd802181de6f74571dcc.txt': 'f5110972dedad2b4e9d314518daf3b7d72d6e02e499acd802181de6f74571dcc', 'MediaHub-Tools/licenses/voice-runtime/texts/014b1b1ad74cf00997f7081a1635c3c203cd70c08f39c13d9a39347fcd464979.txt': '014b1b1ad74cf00997f7081a1635c3c203cd70c08f39c13d9a39347fcd464979', 'MediaHub-Tools/licenses/voice-runtime/texts/464569596b7e6162762669e4e4d1fe8d2618c03901ca7ba36e2603415fb6865d.txt': '464569596b7e6162762669e4e4d1fe8d2618c03901ca7ba36e2603415fb6865d', 'MediaHub-Tools/licenses/voice-runtime/texts/8b2e8a4aa8a98ed811f17be2807b1eb90dcb021c1e5a0304d784d0a24f4ee907.txt': '8b2e8a4aa8a98ed811f17be2807b1eb90dcb021c1e5a0304d784d0a24f4ee907', 'MediaHub-Tools/licenses/voice-runtime/texts/5e6d496ace27b9b277e2311f894c8100660e8c95ce909c1c1f1abb4702946415.txt': '5e6d496ace27b9b277e2311f894c8100660e8c95ce909c1c1f1abb4702946415', 'MediaHub-Tools/licenses/voice-runtime/texts/c04661685cff9d8035fe1c4c3ab357e7f7633cafc06a73e9d90c3c5fede8a86a.txt': 'c04661685cff9d8035fe1c4c3ab357e7f7633cafc06a73e9d90c3c5fede8a86a', 'MediaHub-Tools/licenses/voice-runtime/texts/6cc2ed6e35b8f376ff3d8f86aeef4e0c34c2309bd6f4a0565936d577839ba023.txt': '6cc2ed6e35b8f376ff3d8f86aeef4e0c34c2309bd6f4a0565936d577839ba023', 'MediaHub-Tools/licenses/voice-runtime/texts/2a6ebb495e26dd5f88cbc40c593733da6edb27b64936f70409cd5a1acafb1c32.txt': '2a6ebb495e26dd5f88cbc40c593733da6edb27b64936f70409cd5a1acafb1c32', 'MediaHub-Tools/licenses/voice-runtime/texts/e4c4acc31e8287066d7c995d26e3ef902ca1977ee187b260b11c278366503811.txt': 'e4c4acc31e8287066d7c995d26e3ef902ca1977ee187b260b11c278366503811', 'MediaHub-Tools/licenses/voice-runtime/texts/f0f5c56b298ec9795df1199edc328a987242716d14a1bde6813112e22dc15f99.txt': 'f0f5c56b298ec9795df1199edc328a987242716d14a1bde6813112e22dc15f99', 'MediaHub-Tools/licenses/voice-runtime/texts/007bc30a58fa40a996e772047120de4eaf31f5110e4f9c3b5f93fcdfbe2eaca1.txt': '007bc30a58fa40a996e772047120de4eaf31f5110e4f9c3b5f93fcdfbe2eaca1', 'MediaHub-Tools/licenses/voice-runtime/texts/82b1038521b0696c63c90b31ed4a0a2c9c4c16871c648b157b07ca44b6f18f8d.txt': '82b1038521b0696c63c90b31ed4a0a2c9c4c16871c648b157b07ca44b6f18f8d', 'MediaHub-Tools/licenses/voice-runtime/texts/07a5e9819f727b4986ad2829c7a29a6320d42575f720eb24d71b7fef573a0286.txt': '07a5e9819f727b4986ad2829c7a29a6320d42575f720eb24d71b7fef573a0286', 'MediaHub-Tools/licenses/voice-runtime/texts/ecd5f3320c3064582c4ebd53e413d8cd3ee5bb85f039e4137a3e9d3497a43cd4.txt': 'ecd5f3320c3064582c4ebd53e413d8cd3ee5bb85f039e4137a3e9d3497a43cd4', 'MediaHub-Tools/licenses/voice-runtime/texts/fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de.txt': 'fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de', 'MediaHub-Tools/licenses/voice-runtime/texts/130e3a64d5fdd5d096a752694634a7d9df284469de86e5732100268041e3d686.txt': '130e3a64d5fdd5d096a752694634a7d9df284469de86e5732100268041e3d686', 'MediaHub-Tools/licenses/voice-runtime/catalog.json': '9e6b6f0c30a730c9c19c58ae268a497c08994f9867cbd6cdd566f75603c45b5a', 'MediaHub-Tools/licenses/voice-runtime/texts/ad6f5853fba0ca0d159d0f58d49ae49830c2f8c93f7a92648b9ce90adb4c6ccd.txt': 'ad6f5853fba0ca0d159d0f58d49ae49830c2f8c93f7a92648b9ce90adb4c6ccd', 'MediaHub-Tools/licenses/voice-runtime/texts/49cf79bdb35734b52fe6203013b3bd759f81e998cd32aa2c65c51db9a88c61d2.txt': '49cf79bdb35734b52fe6203013b3bd759f81e998cd32aa2c65c51db9a88c61d2', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_install_control.py': 'c10780fc43c62872ca31e1f16f381d8db457dae2a6f9f7c8a41e7681de143442', 'MediaHub-Plugins/ai_node_plugins/voice_assistant/mediahub_voice_core/reviewed_assets.py': '931fd0ca65b69f28b6d7240f1b7dffeffd49f680b5b2ff18a511d62ffe90f5df', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_private_registration.py': '67a027f8fa48f2dc24d9686cbd5764687bad8ea69c86e6cecf7ac4801bb55b24', 'MediaHub-AI-Node/windows_compute_node/plugins/loader.py': '93844fbb769fe1922c7f4b4a710208dda8065db253485f2b0b21dfd5acd701a2', 'MediaHub-AI-Node/windows_compute_node/runtime_support/voice_model_groups.py': '0c00bdd186468ef56cd06a759b4e992b225c2a46f7641f45553fa73ff0297190', 'MediaHub-Plugins/ai_node_plugins/voice_assistant/plugin.py': '5ec31aa3d8dc7952f241bb8e308b793df4d6f97079567c53716bffefa747ad99', 'MediaHub-Plugins/ai_node_plugins/voice_assistant/mediahub_voice_core/piper_lifecycle.py': '21266d95678b93752df6432334795addd3b1ca0d17ac7f5e710fe9e43c668324', 'MediaHub-AI-Node/windows_compute_node/tray/voice_settings_window.py': 'c61cfdf4d180ecff1806cd4a8c82d73d7990719053bfae5781de7528a59fd787', 'MediaHub-Plugins/ai_node_plugins/voice_assistant/mediahub_voice_core/piper_node_cuda.py': 'fd6166c12cad949fdc4a32b43258c96c218ada8ad7f6262890d52adb0bb6da22', 'MediaHub-Plugins/tools/dev/plugin_nulltest/MediaHub_VoiceDevNulltest.py': 'e6b26bc412a6f4ac4d2d680fcde53344b1b1deda533b975dcef58e90612494cc', 'MediaHub-Plugins/tools/dev/plugin_nulltest/MediaHub_VoiceSourceInputs.py': '34130e0c0a29c9347c88dae54a17e5717c0e018c57c4ed82ccf6ff4b034ebe9a', 'MediaHub-Plugins/tools/dev/plugin_nulltest/MediaHub_VoiceBootstrap.ps1': 'b89bb715b7466b1ff8af8833b12385e501c50535da1c2d595f0584014f099ba9', 'MediaHub-Plugins/voice_release_gate.py': 'd956723ca50416c79d3e5e847d7c111f9667973a45efe8012e6f669bfe44407b', 'MediaHub-Plugins/ai_node_plugins/voice_assistant/tests/piper_practice.py': '2d8de99eb60635ef1d27ab2dd0dc3656651cc6af533796c4e3655d6ffc72e26d'}


def digest(data): return hashlib.sha256(data).hexdigest()

def plain(p, root, missing=False):
    p=Path(os.path.abspath(p)); root=Path(os.path.abspath(root))
    if not p.is_relative_to(root): raise ValueError("Outside permitted directory: "+str(p))
    for q in (p,*p.parents):
        if q==root.parent: break
        try: s=q.lstat()
        except FileNotFoundError:
            if missing and q==p: continue
            raise
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:
            raise ValueError("Linked path refused: "+str(q))
    return p


def read_pinned(path,root,expected,max_bytes=16*1024*1024):
    p=plain(path,root)
    if not p.is_file() or p.stat().st_size>max_bytes: raise ValueError("Unexpected source size/type: "+str(p))
    data=p.read_bytes()
    if digest(data)!=expected: raise ValueError("Source changed, review before packaging: "+str(p))
    return data


def replace_once(text,before,after):
    if text.count(before)!=1: raise ValueError("Standalone source anchor changed")
    return text.replace(before,after,1)


def standalone_runner(data):
    text=data.decode('utf-8-sig')
    text=replace_once(text,"        archives=None; wheels=None; models=None; cpython=None\n", """        if not args.runtime_online: raise ValueError('Standalone kit requires the approved online path')
        pkg=verify(plugins.parent/'packages/MediaHub_VoiceAssistant_v0.1.0-dev.mhaiplugin','__CANDIDATE_SHA__')
        with zipfile.ZipFile(pkg) as candidate_zip:
            if len(candidate_zip.namelist())!=35 or candidate_zip.testzip() is not None: raise ValueError('Candidate inventory invalid')
        archives=None; wheels=None; models=None; cpython=None
""".replace('__CANDIDATE_SHA__',CANDIDATE_SHA))
    before="""        candidate=root/'candidate'
        script=plain(plugins/'tools/dev/plugin_nulltest/MediaHub_VoicePackageRegression.py')
        command([sys.executable,'-B',script,node,plugins,'--build-candidate',candidate],report/'candidate_build.log')
        info=json.loads((candidate/'candidate.json').read_text(encoding='utf-8'))
        pkg=verify(Path(info['package']),info['sha256'])
        if pkg.parent!=(candidate/'packages').resolve() or info['public_install_blocked'] is not True: raise ValueError('Candidate proof invalid')
        status['candidate']=info
        inst=ComputePluginInstaller(plugin_root=root/'inspection_only')
"""
    after="""        inst=ComputePluginInstaller(plugin_root=root/'inspection_only')
        manifest=inst.inspect_package(pkg)
        if manifest.get('id')!='mediahub.voice_assistant' or manifest.get('package_stage')!='inspection_only' or manifest.get('catalog',{}).get('auto_install') is not False:
            raise ValueError('Unexpected packaged private Voice candidate')
        status['candidate']={'package':str(pkg),'sha256':'__CANDIDATE_SHA__','archive_files':35,'source':'included_private_candidate','public_install_blocked':True}
        status['standalone_voice_scope']=True
""".replace('__CANDIDATE_SHA__',CANDIDATE_SHA)
    text=replace_once(text,before,after)
    ast.parse(text)
    return text.encode('utf-8')


def immutable_cuda_adapter(data):
    text=data.decode('utf-8-sig')
    old="""            # A reviewed production asset needs a new package hash and a reviewed manifest.
            if manifest.get('release_ready') is not True:
                raise ValueError('CUDA archive is still a private DEV candidate')
"""
    new="""            # The historical manifest is not a rights grant. Only an externally
            # approved, byte-identical catalog entry may authorize this immutable archive.
            if not approved(spec):
                raise ValueError('CUDA archive has no approved external catalog entry')
            if manifest.get('release_ready') is not True and not (
                    manifest.get('release_ready') is False
                    and spec['id']=='voice-piper-cuda-addon'
                    and spec['package_sha256']=='__CUDA_SHA__'):
                raise ValueError('CUDA archive is still a private DEV candidate')
""".replace('__CUDA_SHA__',CUDA_ARCHIVE_SHA)
    text=replace_once(text,old,new);ast.parse(text);return text.encode('utf-8')


def kit_files(base, candidate):
    files={n:read_pinned(base/n,base,h) for n,h in SOURCE_PINS.items()}
    files['packages/'+CANDIDATE_NAME]=read_pinned(candidate,candidate.parent,CANDIDATE_SHA)
    from io import BytesIO
    with zipfile.ZipFile(BytesIO(files['packages/'+CANDIDATE_NAME])) as z:
        names=z.namelist()
        if len(names)!=35 or len(set(names))!=35 or z.testzip() is not None: raise ValueError('Candidate inventory invalid')
        doc=json.loads(z.read('mediahub.voice_assistant/plugin.json'))
        if doc.get('id')!='mediahub.voice_assistant' or doc.get('package_stage')!='inspection_only' or doc.get('catalog',{}).get('auto_install') is not False: raise ValueError('Not private Voice candidate')
    n=HELPERS+'MediaHub_VoiceDevNulltest.py'; files[n]=standalone_runner(files[n])
    n=HELPERS+'MediaHub_VoiceRuntimeInputs.py'; old=digest(files[n]); files[n]=immutable_cuda_adapter(files[n]); new=digest(files[n])
    boot=HELPERS+'MediaHub_VoiceBootstrap.ps1';b=files[boot].decode('utf-8-sig');b=replace_once(b,old,new);files[boot]=b'\xef\xbb\xbf'+b.encode('utf-8')
    # The bootstrap pins are now relative to this kit, not to local repositories.
    notes=('PRIVATE DEV - not a publishable asset. Extract completely, then run Start-VoiceNulltest.ps1 -Mode cpu (plan only).\n'
           'No Git checkout, system Python, old DEV input paths or live microphone needed for plan.\n'
           'The -Run switch requires explicit noncommercial/CUDA acknowledgements and all existing download policy checks.\n'
           'This is the Voice runtime and TTS part of the shared nulltest, not the full Node/Whisper/chat installation.\n'
           'Current package/catalog policy remains blocked; no downloads possible until reviewed catalog and pins are updated.\n'
           'The CUDA archive is not rebuilt; the generated adapter accepts its historical marker only if the exact SHA256 is externally approved.\n'
           'The original repository helpers and existing v1.0.36 private package remain unchanged.\n').encode('utf-8')
    files['README-PRIVATE.txt']=notes
    # Embedded expected hashes of all files used by the starter (no untrusted JSON read before validation).
    manifest={n:digest(b) for n,b in sorted(files.items())}
    files['Start-VoiceNulltest.ps1']=b'\xef\xbb\xbf'+WRAPPER.replace('__PINS_JSON__',json.dumps(manifest,indent=2)).encode('utf-8')
    return files


def build(base,candidate,out):
    files=kit_files(base,candidate);out=plain(out,out.parent,missing=True)
    def verify(p):
        with zipfile.ZipFile(p) as z:
            if len(z.namelist())!=len(files) or set(z.namelist())!=set(files) or z.testzip() is not None: raise ValueError('Standalone kit inventory mismatch')
            for n,data in files.items():
                if z.read(n)!=data: raise ValueError('Standalone kit content mismatch: '+n)
    created=False
    try:
        if not out.exists():
            with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
                created=True
                for n,b in sorted(files.items()):
                    info=zipfile.ZipInfo(n,date_time=(2020,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)
        verify(out)
    except BaseException:
        if created: out.unlink(missing_ok=True)
        raise
    return {'path':str(out),'sha256':digest(out.read_bytes()),'entries':len(files),'bytes':out.stat().st_size,'created':created,'public':False,'candidate_sha256':CANDIDATE_SHA}

WRAPPER = r"""param([ValidateSet('cpu','gpu','all')][string]$Mode='cpu', [switch]$Run, [switch]$AcknowledgeNonCommercial, [switch]$AcknowledgeCUDA, [string]$TestRoot='')
$ErrorActionPreference='Stop'
$kit=[IO.Path]::GetFullPath($PSScriptRoot)
$pins=@'
__PINS_JSON__
'@
$pins=$pins | ConvertFrom-Json
# No Python, Git, configured Node, or local development checkout for the plan.
function Assert-PlainPath([string]$Path) {
    $p=[IO.Path]::GetFullPath($Path)
    while($p) {
        if(Test-Path -LiteralPath $p) {
            $i=Get-Item -LiteralPath $p -Force -ErrorAction Stop
            if($i.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw "Linked path refused: $p"}
        }
        $parent=[IO.Path]::GetDirectoryName($p);if(-not $parent -or $parent -eq $p){break};$p=$parent
    }
}
Assert-PlainPath $kit
foreach($pin in $pins.PSObject.Properties) {
    $p=Join-Path $kit $pin.Name;Assert-PlainPath $p
    if(-not (Test-Path -LiteralPath $p -PathType Leaf)){throw "Missing standalone file: $p"}
    if((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant() -cne [string]$pin.Value){throw "Standalone file changed: $p"}
}
$helpers=Join-Path $kit 'MediaHub-Plugins\tools\dev\plugin_nulltest'
. (Join-Path $helpers 'MediaHub_VoiceBootstrap.ps1')
$plan=Get-MHBootstrapPlan $kit $Mode
if(-not $Run){
    [pscustomobject]@{scope='standalone_voice_runtime_plan';requires_checkout=$false;requires_installed_python=$false;no_download=$true;release_ready=(@($plan.blocked).Count -eq 0);full_online_nulltest=$false;blocked=@($plan.blocked);mode=$Mode;runtime_bytes=$plan.runtime.download_bytes;model_bytes=$plan.sources.model_bytes;candidate='included private package'} | ConvertTo-Json -Depth 10
    exit 0
}
# Fail BEFORE any network or output directory. Private policy remains mandatory.
Assert-MHBootstrapReady $plan
if(-not $AcknowledgeNonCommercial){throw 'Explicit noncommercial/model license acknowledgement required.'}
if($Mode -ne 'cpu' -and -not $AcknowledgeCUDA){throw 'Explicit CUDA license acknowledgement required.'}
if(-not [Environment]::Is64BitOperatingSystem){throw 'Windows x64 required.'}
if(-not $TestRoot){throw 'Specify a new external test directory with -TestRoot.'}
$TestRoot=[IO.Path]::GetFullPath($TestRoot);Assert-PlainPath $TestRoot
if(Test-Path -LiteralPath $TestRoot){throw 'Fresh test directory required.'}
if($TestRoot.StartsWith($kit.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase) -or $kit.StartsWith($TestRoot.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Test directory must be outside kit.'}
$parent=[IO.Path]::GetDirectoryName($TestRoot)
if(-not (Test-Path -LiteralPath $parent -PathType Container)){throw 'Test parent must exist.'}
$disk=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($TestRoot));$min=if($Mode -eq 'cpu'){8GB}else{18GB}
if($disk.AvailableFreeSpace -lt $min){throw 'Insufficient disk space.'}
New-Item -ItemType Directory -Path $TestRoot -ErrorAction Stop | Out-Null
$bootRoot=Join-Path $TestRoot '_VoiceBootstrap'
New-Item -ItemType Directory -Path $bootRoot -ErrorAction Stop | Out-Null
try {
    $archive=Join-Path $bootRoot $script:MHBootstrapPythonName
    Receive-MHBootstrapPython $archive
    $python=Expand-MHBootstrapZip $archive (Join-Path $bootRoot 'python') $script:MHBootstrapPythonSha
    & $python -I -B -c 'import sys,venv,ensurepip; assert sys.version_info[:3]==(3,12,10); assert sys.maxsize>2**32'
    if($LASTEXITCODE -ne 0){throw 'Bootstrap Python healthcheck failed.'}
    $node=Join-Path $kit 'MediaHub-AI-Node';$plugins=Join-Path $kit 'MediaHub-Plugins';$tools=Join-Path $kit 'MediaHub-Tools'
    & $python -E -s -B (Join-Path $helpers 'MediaHub_VoiceSourceInputs.py') --node $node --tools $tools --mode $Mode --require-ready
    if($LASTEXITCODE -ne 0){throw 'Source preflight failed.'}
    $cudaAck=if($Mode -eq 'cpu'){'NEIN'}else{'JA'}
    & $python -E -s -B (Join-Path $helpers 'MediaHub_VoiceDevNulltest.py') --node $node --plugins $plugins --tools $tools --output (Join-Path $TestRoot 'Voice_DEV') --mode $Mode --private-ack JA --cuda-ack $cudaAck --runtime-online --download-ack JA --bootstrap-archive $archive
    if($LASTEXITCODE -ne 0){throw 'Standalone Voice test failed; report in Voice_DEV.'}
} finally {if(Test-Path -LiteralPath $bootRoot){Assert-PlainPath $bootRoot;Remove-Item -LiteralPath $bootRoot -Recurse -Force -ErrorAction Stop}}
"""
