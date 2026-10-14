from unittest import TestCase

from .helpers import importar


class ModuleImportTests(TestCase):

    def test_01_verificar_perfil_voz(self):
        importar("verificar_perfil_voz", self)

    def test_02_services_piston_launcher(self):
        importar("services.piston_launcher", self)

    def test_03_services_gender_corrector(self):
        importar("services.gender_corrector", self)

    def test_04_services_ai_agent(self):
        importar("services.ai_agent", self)

    def test_05_services_ollama_launcher(self):
        importar("services.ollama_launcher", self)

    def test_06_services_chistes_manager(self):
        importar("services.chistes_manager", self)

    def test_07_services_web_search(self):
        importar("services.web_search", self)

    def test_08_services_image_vision(self):
        importar("services.image_vision", self)

    def test_09_services_context_injector(self):
        importar("services.context_injector", self)

    def test_10_services_background_monitor(self):
        importar("services.background_monitor", self)

    def test_11_services_file_search_engine(self):
        importar("services.file_search_engine", self)

    def test_12_model_task_manager(self):
        importar("model.task_manager", self)

    def test_13_model_constantes(self):
        importar("model.constantes", self)

    def test_14_model_memory_manager(self):
        importar("model.memory_manager", self)

    def test_15_model_config_manager(self):
        importar("model.config_manager", self)

    def test_16_model_code_verifier(self):
        importar("model.code_verifier", self)

    def test_17_model_code_editor(self):
        importar("model.code_editor", self)

    def test_18_utils_system_tools(self):
        importar("utils.system_tools", self)

    def test_19_utils_paths_utils(self):
        importar("utils.paths_utils", self)

    def test_20_utils_file_reader(self):
        importar("utils.file_reader", self)

    def test_21_services_voice_voice_output(self):
        importar("services.voice.voice_output", self)

    def test_22_services_voice_voice_model_downloader(self):
        importar("services.voice.voice_model_downloader", self)

    def test_23_services_voice_voice_input(self):
        importar("services.voice.voice_input", self)

    def test_24b_view_agent_trace(self):
        importar("view.tabs.agent_trace", self)

    def test_24_services_tools(self):
        importar("services.tools", self)
        importar("services.tools.registro", self)
        importar("services.tools.protocolo", self)
        importar("services.tools.autocorrector", self)
        importar("services.tools.permisos", self)
        importar("services.tools.traza", self)
        importar("services.tools.plan", self)
        importar("services.tools.catalogo", self)
        importar("services.tools.bucle", self)
        importar("services.tools.asistente_local", self)

    def test_25_services_search(self):
        importar("services.search_launcher", self)
        importar("services.web_providers", self)
