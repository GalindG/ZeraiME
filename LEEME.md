# Leeme --- Documentación técnica de ZeraiME

> Documentación de referencia para entender la estructura,
> responsabilidades y uso de las funciones del proyecto.

## 1. Cómo está organizado el código

El proyecto separa la lógica principal en varias capas: configuración y
persistencia, servicios de IA, voz, herramientas del sistema, ejecución
de código, búsqueda de archivos y vista gráfica. La interfaz (`view/`)
consume servicios y modelos; los módulos de `model/` mantienen estado y
configuración; los servicios (`services/`) concentran operaciones
externas o pesadas.

La regla práctica para recorrer el repositorio es: **vista →
servicio/controlador → modelo/utilidad**. Cuando una función modifica
archivos, inicia procesos, toca audio o hace una petición de red, esa
función aparece marcada en su sección para localizar rápidamente los
efectos secundarios.

## 2. Cómo leer esta documentación

-   **Pública:** nombre sin `_` inicial; normalmente forma parte de la
    API interna que otros módulos consumen.
-   **Interna:** nombre que empieza por `_`; es una pieza auxiliar del
    módulo y no debería llamarse desde cualquier parte sin necesidad.
-   **Método:** pertenece a una clase y trabaja con el estado de una
    instancia.
-   **Qué modifica o toca:** indican si la función toca disco, red,
    procesos, audio o interfaz.

## 3. Resumen de módulos

  --------------------------------------------------------------------------------------------------------
               Módulo          Ruta Función                                                  métodos
  ------------ --------------- ---------------------------------------------------------------------------
             1 Verificación y  `model/code_verifier.py`                             4
               reparación de                                                                 
               código                                                                        

             2 Gestión de      `model/config_manager.py`                                     12
               perfiles y                                                                    
               configuración                                                                 

             3 Constantes y    `model/constantes.py`                                         1
               selección de                                                                  
               modelos                                                                       

             4 Memoria         `model/memory_manager.py`                                     10
               persistente                                                                   

             5 Gestión de      `model/task_manager.py`                                       6
               tareas                                                                        

             6 Entrada de voz  `controller/voice_input.py`                                   23

             7 Salida de voz y `services/voice/voice_output.py`                              16
               Piper                                                                         

             8 Agente          `services/ai_agent.py`                                        38
               principal de IA                                                               

             9 Monitor del     `services/system_monitor.py + servicios relacionados`         13
               sistema y                                                                     
               chistes                                                                       

            10 Identidad,      `services/file_indexer.py + servicios relacionados`           55
               indexación y                                                                  
               búsqueda de                                                                   
               archivos                                                                      

            11 Ollama y        `services/ollama_launcher.py + services/piston_launcher.py`   59
               Piston/Docker                                                                 

            12 Rutas y datos   `utils/paths_utils.py`                                        5
               de aplicación                                                                 

            13 Herramientas    `utils/system_tools.py`                                       14
               del sistema y                                                                 
               datos externos                                                                

            14 Pestaña de chat `view/tabs/chat_tab.py`                                       80

            15 Pestaña general `view/tabs/general_tab.py`                                    28

            16 Pestaña de      `view/tabs/programs_tab.py`                                   8
               programas                                                                     

            17 Ventana         `view/main_window.py`                                         65
               principal y                                                                   
               controles de                                                                  
               interfaz                                                                      

            18 Avatares e      `view/avatar.py + view/dialogos relacionados`                 20
               interfaz de                                                                   
               Docker                                                                        

            19 Burbuja         `floating_bubble.py + view/loading_dialog.py`                 15
               flotante y                                                                    
               diálogo de                                                                    
               carga                                                                         

            20 Arranque y DPI  `main.py / launcher`                                          2
               de Windows                                                                    
  --------------------------------------------------------------------------------------------------------

## 4. Índice de funciones y métodos

### 1. Verificación y reparación de código

-   `extraer_codigo()` --- pública
-   `_quitar_strings_y_comentarios()` --- interna
-   `sugerir_ubicacion_llave_faltante()` --- pública
-   `verificar_codigo()` --- pública

### 2. Gestión de perfiles y configuración

-   `_sanitizar_nombre()` --- interna
-   `_ruta_perfil()` --- interna
-   `_migrar_config_vieja_si_hace_falta()` --- interna
-   `listar_perfiles()` --- pública
-   `obtener_perfil_activo()` --- pública
-   `establecer_perfil_activo()` --- pública
-   `cargar_configuracion()` --- pública
-   `guardar_configuracion()` --- pública
-   `crear_perfil()` --- pública
-   `eliminar_perfil()` --- pública
-   `agregar_programa()` --- pública
-   `eliminar_programa()` --- pública

### 3. Constantes y selección de modelos

-   `_cargar_config_modelos()` --- interna

### 4. Memoria persistente

-   `cargar_memoria()` --- pública
-   `guardar_memoria()` --- pública
-   `_marcar_uso()` --- interna
-   `_limitar_lista()` --- interna
-   `_agregar_a_lista_con_tope()` --- interna
-   `_podar_memoria_si_excede()` --- interna
-   `agregar_nota()` --- pública
-   `eliminar_nota()` --- pública
-   `extraer_y_guardar()` --- pública
-   `formatear_memoria_para_prompt()` --- pública

### 5. Gestión de tareas

-   `cargar_tareas()` --- pública
-   `guardar_tareas()` --- pública
-   `agregar_tarea()` --- pública
-   `obtener_tareas_vencidas()` --- pública
-   `marcar_notificada()` --- pública
-   `formatear_pendientes_texto()` --- pública

### 6. Entrada de voz

-   `_callback_audio()` --- interna
-   `precalentar_microfono()` --- pública
-   `iniciar_grabacion()` --- pública
-   `detener_grabacion()` --- pública
-   `_extraer_huella()` --- interna
-   `_similitud_coseno()` --- interna
-   `enrolar_voz_usuario()` --- pública
-   `_es_voz_del_usuario()` --- interna
-   `_quitar_nombre_ia_duplicado()` --- interna
-   `_construir_kwargs_transcribe_extra()` --- interna
-   `_transcribir()` --- interna
-   `identificar_palabra_dudosa()` --- pública
-   `_es_termino_forzado()` --- interna
-   `_marcar_si_fantasma()` --- interna
-   `_sugerir_correccion_vocabulario()` --- interna
-   `guardar_correccion_vocabulario()` --- pública
-   `agregar_terminos_vocabulario()` --- pública
-   `_corregir_nombre_asistente()` --- interna
-   `_limpiar()` --- interna
-   `procesar_audio()` --- pública
-   `modelo_ya_existe()` --- pública
-   `descargar_modelo_voz()` --- pública
-   `obtener_modelo()` --- pública

### 7. Salida de voz y Piper

-   `_descargar_voz_default()` --- interna
-   `establecer_callbacks_animacion()` --- pública
-   `_limpiar_para_voz()` --- interna
-   `listar_voces_disponibles()` --- pública
-   `ruta_voz()` --- pública
-   `voz_existe()` --- pública
-   `asegurar_piper_y_voz_default()` --- pública
-   `_avisar()` --- interna
-   `_descargar_y_extraer_piper()` --- interna
-   `descargar_voz_por_url()` --- pública
-   `voz_por_defecto_disponible()` --- pública
-   `hablar()` --- pública
-   `detener_habla()` --- pública
-   `_asegurar_hilo()` --- interna
-   `_aplicar_tono()` --- interna
-   `_bucle_habla()` --- interna

### 8. Agente principal de IA

-   `_quitar_etiqueta_voz()` --- interna
-   `_quitar_saludo_vocativo()` --- interna
-   `_extraer_descripcion_visual()` --- interna
-   `_responder_descripcion_imagen()` --- interna
-   `_es_consulta_ubicacion()` --- interna
-   `_quitar_vocativo_inicial()` --- interna
-   `liberar_vram()` --- pública
-   `precargar_modelo_chat()` --- pública
-   `_detectar_apertura_directa()` --- interna
-   `_construir_descripcion_recordatorio()` --- interna
-   `_es_pregunta_factual()` --- interna
-   `_es_consulta_bateria()` --- interna
-   `_es_consulta_clima()` --- interna
-   `_gestionar_ventana_deslizante()` --- interna
-   `_marcar_ultimo_turno()` --- interna
-   `reiniciar_memoria()` --- pública
-   `deshacer_ultimo_turno()` --- pública
-   `editar_ultimo_mensaje_ia()` --- pública
-   `_contiene_indicio_de_codigo()` --- interna
-   `_es_mensaje_tecnico()` --- interna
-   `_es_comando_os()` --- interna
-   `_construir_instruccion_sistema()` --- interna
-   `_texto_contiene_palabra()` --- interna
-   `_quitar_frases_de_soporte()` --- interna
-   `_respuestas_son_similares()` --- interna
-   `_limpiar_basura_generada()` --- interna
-   `_es_peticion_de_receta()` --- interna
-   `_construir_query_receta()` --- interna
-   `_quiere_respuesta_larga()` --- interna
-   `_forzar_brevedad()` --- interna
-   `_limpiar_respuesta_chat()` --- interna
-   `_obtener_llm()` --- interna
-   `_construir_instruccion_documento()` --- interna
-   `generar_reaccion_autonoma()` --- pública
-   `_obtener_prefill_memoria()` --- interna
-   `_en_cooldown()` --- interna
-   `invocar_ia()` --- pública

### 9. Monitor del sistema y chistes

-   \``SystemMonitor` · **init**()\` --- interna
-   `_loop()` --- interna
-   `_cargar_chistes()` --- interna
-   `_guardar_chistes()` --- interna
-   `_buscar_existente()` --- interna
-   `_elegir_offline()` --- interna
-   `_chiste_esta_completo()` --- interna
-   `_parece_chiste()` --- interna
-   `_limpiar_chiste_extraido()` --- interna
-   `_scrape_y_extraer_chistes()` --- interna
-   `_buscar_chiste_online()` --- interna
-   `borrar_ultimo_chiste()` --- pública
-   `obtener_chiste()` --- pública

### 10. Identidad, indexación y búsqueda de archivos

-   `inyectar_identidad_oculta()` --- pública
-   `calcular_estructura_carpetas()` --- pública
-   `formatear_tamano()` --- pública
-   `_es_reparse_point()` --- interna
-   `_archivos_directos()` --- interna
-   `_escanear_carpeta()` --- interna
-   `__init__()` --- interna
-   `reindexar()` --- pública
-   `_guardar_cache()` --- interna
-   `cargar_cache()` --- pública
-   `buscar_por_nombre()` --- pública
-   \``FileIndexer` · \_normalizar()\` --- interna
-   `buscar_por_extension()` --- pública
-   `buscar_fotos()` --- pública
-   `buscar_por_tamano()` --- pública
-   `buscar_por_fecha()` --- pública
-   `_filtrar_por_fecha()` --- interna
-   `_normalizar_para_idioma()` --- interna
-   `detectar_idioma_nombre()` --- pública
-   `buscar_por_idioma()` --- pública
-   `_detectar_idioma_solicitado()` --- interna
-   `_es_consulta_captura_pantalla()` --- interna
-   `buscar_capturas_pantalla()` --- pública
-   `_detectar_extensiones()` --- interna
-   `_ultimo_dia_del_mes()` --- interna
-   `_numero_fecha_a_int()` --- interna
-   `_delta_por_unidad()` --- interna
-   `interpretar_consulta_fecha()` --- pública
-   `_numero_a_mb()` --- interna
-   `interpretar_consulta_top_pesados()` --- pública
-   `interpretar_consulta_tamano()` --- pública
-   `_detectar_texto_nombre()` --- interna
-   `interpretar_consulta_ia()` --- pública
-   `interpretar_consulta_combinada()` --- pública
-   `interpretar_consulta()` --- pública
-   `_fecha_a_timestamp()` --- interna
-   `_a_float_seguro()` --- interna
-   `ejecutar_filtro()` --- pública
-   `formatear_resultado_legible()` --- pública
-   `_corregir_bienvenida()` --- interna
-   `_reemplazar()` --- interna
-   `_es_invariable()` --- interna
-   `inflect_gender()` --- pública
-   `_respetar_mayusculas()` --- interna
-   `_pluralizar()` --- interna
-   `_singularizar()` --- interna
-   `_conjugar_persona()` --- interna
-   `_detectar_referente()` --- interna
-   `_forzar_participio_masc_sing()` --- interna
-   `corregir_gramatica()` --- pública
-   `_resolver_barras_ambiguas()` --- interna
-   `_sujeto_cercano()` --- interna
-   `_concordancia_articulo_adjetivo()` --- interna
-   `_corregir_reciprocidad()` --- interna
-   `corregir_genero()` --- pública

### 11. Ollama y Piston/Docker

-   `verificar_modelos_descargados()` --- pública
-   `asegurar_ollama_activo()` --- pública
-   `_docker_disponible()` --- interna
-   `_piston_responde()` --- interna
-   `_levantar_contenedor()` --- interna
-   `docker_disponible()` --- pública
-   `_esperar_a_que_piston_responda()` --- interna
-   `_lenguajes_instalados()` --- interna
-   `piston_ya_listo()` --- pública
-   `iniciar_piston()` --- pública
-   `avisar()` --- pública
-   `_termino_parece_valido()` --- interna
-   `_contar_palabras_extra()` --- interna
-   `_limpiar_termino_receta()` --- interna
-   `__init__()` --- interna
-   `handle_starttag()` --- pública
-   `handle_endtag()` --- pública
-   `handle_data()` --- pública
-   `obtener_texto()` --- pública
-   `_extraer_texto_pagina()` --- interna
-   `_parsear_pasos()` --- interna
-   `_parsear_ingredientes()` --- interna
-   `_recortar_a_seccion_receta()` --- interna
-   `_parsear_receta_estructurada()` --- interna
-   `_parece_receta_valida_estricta()` --- interna
-   `_extraer_seccion_receta()` --- interna
-   `obtener_receta_estructurada()` --- pública
-   `_parece_lista_palabras_clave()` --- interna
-   `_construir_patron_conversion()` --- interna
-   `verificar_conexion()` --- pública
-   `_cache_obtener()` --- interna
-   `_cache_guardar()` --- interna
-   `_convertir_unidad()` --- interna
-   `_convertir_moneda()` --- interna
-   `intentar_conversion()` --- pública
-   `_cargar_info_aprendida()` --- interna
-   `_guardar_info_aprendida_disco()` --- interna
-   `_guardar_dato_aprendido()` --- interna
-   `_buscar_en_info_aprendida()` --- interna
-   `_parece_opinion_personal()` --- interna
-   `_parece_spam_o_anuncio()` --- interna
-   `_es_boilerplate_navegacion()` --- interna
-   `_limpiar_termino()` --- interna
-   `_limpiar_texto_extraido()` --- interna
-   `_es_snippet_en_espanol()` --- interna
-   `_validar_relevancia_wikipedia()` --- interna
-   `_buscar_wikipedia()` --- interna
-   `_puntuar_candidato_ddg()` --- interna
-   `_recolectar_candidatos_ddg()` --- interna
-   `_buscar_duckduckgo()` --- interna
-   `_buscar_online()` --- interna
-   `_preparar_contexto()` --- interna
-   `_puntuar_calidad_receta()` --- interna
-   `_puntuar_calidad_texto()` --- interna
-   `obtener_contexto_factual()` --- pública
-   `_extraer_pdf()` --- interna
-   `_extraer_docx()` --- interna
-   `_extraer_txt()` --- interna
-   `extraer_texto_archivo()` --- pública

### 12. Rutas y datos de aplicación

-   `get_appdata_dir()` --- pública
-   `carpeta_datos()` --- pública
-   `ruta_recurso_empaquetado()` --- pública
-   `aviso_docker_ya_visto()` --- pública
-   `marcar_aviso_docker_visto()` --- pública

### 13. Herramientas del sistema y datos externos

-   `abrir_programa()` --- pública
-   `leer_bateria()` --- pública
-   `elevar_prioridad_ollama()` --- pública
-   `_resolver_ubicacion_por_ip()` --- interna
-   `obtener_ubicacion_actual()` --- pública
-   `leer_ubicacion()` --- pública
-   `_obtener_endpoint_volumen()` --- interna
-   `_set_mute()` --- interna
-   `_set_volumen_absoluto()` --- interna
-   `_obtener_volumen_actual()` --- interna
-   `_describir_codigo_clima()` --- interna
-   `obtener_clima_actual()` --- pública
-   `ejecutar_comando_os()` --- pública
-   `_cumple_condicion()` --- interna

### 14. Pestaña de chat

-   `_autodetectar_lenguaje()` --- interna
-   \``ChatTab` · **init**()\` --- interna
-   `_autodetectar_lenguaje()` --- interna
-   `_abrir_reparacion_rapida()` --- interna
-   `hilo_diagnostico()` --- pública
-   `actualizar()` --- pública
-   `ensamblar_y_enviar()` --- pública
-   \``ChatTab` · \_construir_widgets()\` --- interna
-   \``ChatTab` · \_fijar_tamano_minimo_ventana()\` --- interna
-   `_precalentar_ubicacion()` --- interna
-   `_hilo_preparar_voz()` --- interna
-   `_calcular_wraplength()` --- interna
-   `_on_chat_resize()` --- interna
-   `_reajustar_burbujas()` --- interna
-   \``ChatTab` · \_abrir_menu_codigo()\` --- interna
-   `ensamblar_y_enviar()` --- pública
-   \``ChatTab` · \_abrir_menu_imagen()\` --- interna
-   `elegir_archivo()` --- pública
-   `ensamblar_y_enviar()` --- pública
-   `_hilo_procesar_imagen()` --- interna
-   \``ChatTab` · \_abrir_menu_buscador_archivos()\` --- interna
-   `elegir_carpeta()` --- pública
-   \``ChatTab` · \_hijos_ordenados()\` --- interna
-   `_insertar_nodo()` --- interna
-   `poblar_arbol_raiz()` --- pública
-   `expandir_nodo()` --- pública
-   `doble_clic()` --- pública
-   \``ChatTab` · abrir_en_explorador()\` --- pública
-   `mostrar_menu_contextual()` --- pública
-   `_animar_spinner()` --- interna
-   `mostrar_carga()` --- pública
-   `ocultar_carga()` --- pública
-   \``ChatTab` · iniciar_calculo_estructura()\` --- pública
-   `hilo_calcular_estructura()` --- pública
-   `terminar()` --- pública
-   `reindexar()` --- pública
-   `hilo_reindexar()` --- pública
-   `iniciar_carga_inicial()` --- pública
-   `hilo_carga_inicial()` --- pública
-   `poblar_resultados_planos()` --- pública
-   `filtrar_rapido()` --- pública
-   `buscar_con_ia()` --- pública
-   `hilo_buscar_ia()` --- pública
-   `_extraer_bloque_codigo()` --- interna
-   `_obtener_codigo_original_para_diff()` --- interna
-   `_pintar_diff()` --- interna
-   `_agregar_burbuja()` --- interna
-   `_auto_scroll()` --- interna
-   `_hacer_scroll_abajo()` --- interna
-   \``ChatTab` · \_repetir_en_voz_alta()\` --- interna
-   `_iniciar_edicion_burbuja()` --- interna
-   `guardar()` --- pública
-   `cancelar()` --- pública
-   `_aplicar_edicion_burbuja()` --- interna
-   \``ChatTab` · \_regenerar_ultima_respuesta()\` --- interna
-   \``ChatTab` · \_copiar_texto()\` --- interna
-   `_copiar_chat_completo()` --- interna
-   `_mostrar_toast()` --- interna
-   \``ChatTab` · \_set_estado_modelo()\` --- interna
-   `_apagar_modelo()` --- interna
-   `_liberar_ram_manual()` --- interna
-   `_alternar_voz()` --- interna
-   `_hilo_liberar_ram()` --- interna
-   `_despertar_modelo()` --- interna
-   `_hilo_despertar()` --- interna
-   `_detener_generacion()` --- interna
-   `_bloquear_ui()` --- interna
-   `_desbloquear_ui()` --- interna
-   \``ChatTab` · \_adjuntar_archivo()\` --- interna
-   `_quitar_archivo()` --- interna
-   \``ChatTab` · \_nuevo_chat()\` --- interna
-   `solicitar_confirmacion_voz()` --- pública
-   `confirmar_y_enviar()` --- pública
-   `cancelar()` --- pública
-   `recibir_texto_de_voz()` --- pública
-   `_enviar_mensaje()` --- interna
-   `_hilo_extraccion_e_inferencia()` --- interna
-   `_obtener_respuesta()` --- interna
-   `_finalizar_respuesta()` --- interna
-   `_mostrar_alerta_autonoma()` --- interna

### 15. Pestaña general

-   \``GeneralTab` · **init**()\` --- interna
-   `_construir_widgets()` --- interna
-   `_on_avatar_seleccionado()` --- interna
-   \``GeneralTab` · \_mostrar_estado_perfil()\` --- interna
-   `_on_perfil_seleccionado()` --- interna
-   `_nuevo_perfil()` --- interna
-   `_duplicar_perfil()` --- interna
-   `_eliminar_perfil_actual()` --- interna
-   \``GeneralTab` · \_seleccionar_carpeta()\` --- interna
-   `_guardar()` --- interna
-   `_configurar_voz()` --- interna
-   `_hilo_configurar_voz()` --- interna
-   `_finalizar_configurar_voz()` --- interna
-   \``GeneralTab` · \_mostrar_estado_tts()\` --- interna
-   `_refrescar_voces_tts()` --- interna
-   `_hilo_forzar_descarga_default()` --- interna
-   `_on_voz_tts_seleccionada()` --- interna
-   `_on_cambio_velocidad()` --- interna
-   `_on_cambio_tono()` --- interna
-   `_guardar_ajuste_voz_debounced()` --- interna
-   `_probar_voz()` --- interna
-   `_agregar_dato_manual()` --- interna
-   `_refrescar_memoria()` --- interna
-   `_eliminar_dato()` --- interna
-   \``GeneralTab` · \_mostrar_estado_vocab()\` --- interna
-   `_refrescar_vocabulario()` --- interna
-   `_agregar_palabra_vocab()` --- interna
-   `_eliminar_palabra_vocab()` --- interna

### 16. Pestaña de programas

-   \``ProgramsTab` · **init**()\` --- interna
-   `_construir_formulario()` --- interna
-   `_examinar_archivo()` --- interna
-   `_agregar_programa()` --- interna
-   `_mostrar_estado()` --- interna
-   `_construir_lista()` --- interna
-   `_refrescar_lista()` --- interna
-   `_eliminar_programa()` --- interna

### 17. Ventana principal y controles de interfaz

-   `_desvincular_propietario()` --- interna
-   `_forzar_topmost_real()` --- interna
-   `_obtener_alto_trabajo()` --- interna
-   `_obtener_factor_escala()` --- interna
-   \``CajonDeslizante` · **init**()\` --- interna
-   `_e()` --- interna
-   `_dibujar_pestana()` --- interna
-   `actualizar_hover_por_posicion()` --- pública
-   \``CajonDeslizante` · \_punto_dentro()\` --- interna
-   `_colocar_pestana()` --- interna
-   `_colocar_panel()` --- interna
-   `_animar_hacia()` --- interna
-   `_paso_animacion()` --- interna
-   `set_visible_global()` --- pública
-   `__init__()` --- interna
-   `_forzar_foco_os()` --- interna
-   `_click_entry()` --- interna
-   `_on_mouse_enter()` --- interna
-   `_on_mouse_leave()` --- interna
-   `_on_focus_in()` --- interna
-   `_on_focus_out()` --- interna
-   `_actualizar_alpha_objetivo()` --- interna
-   `_programar_fade()` --- interna
-   `_click_regenerar()` --- interna
-   `_paso_fade()` --- interna
-   `_iniciar_arrastre()` --- interna
-   `_arrastrar()` --- interna
-   `_enviar()` --- interna
-   `_volver_a_modo_escritura()` --- interna
-   `mostrar_respuesta()` --- pública
-   `_partir_en_lineas()` --- interna
-   `_mostrar_siguiente_linea()` --- interna
-   `_cancelar_timer()` --- interna
-   `ocultar()` --- pública
-   `mostrar()` --- pública
-   \``InterfazZerai` · **init**()\` --- interna
-   `esc()` --- pública
-   `_preparar_piston()` --- interna
-   `_tarea()` --- interna
-   `_monitorear_hover()` --- interna
-   `_actualizar_geometria()` --- interna
-   `_construir_cajones()` --- interna
-   `_crear_chat_tab()` --- interna
-   `_construir_boton_maestro()` --- interna
-   `_construir_caja_rapida()` --- interna
-   `_regenerar_desde_caja_rapida()` --- interna
-   `_construir_boton_restaurar()` --- interna
-   `_minimizar_todo()` --- interna
-   `_restaurar_todo()` --- interna
-   `_construir_avatar()` --- interna
-   `_enviar_desde_caja_rapida()` --- interna
-   `_iniciar_arrastre()` --- interna
-   `_arrastrar_boton()` --- interna
-   `_soltar_arrastre()` --- interna
-   `_soltar_boton_maestro()` --- interna
-   `_ejecutar_clic_simple()` --- interna
-   `_ciclo_visibilidad()` --- interna
-   `_set_drawers_visibles()` --- interna
-   `_set_avatar_visible()` --- interna
-   `_alternar_avatar()` --- interna
-   `_cerrar_aplicacion()` --- interna
-   `_alternar_microfono()` --- interna
-   `_descargar_modelo_y_luego_procesar()` --- interna
-   `_tarea_descarga()` --- interna
-   `_procesar_grabacion()` --- interna

### 18. Avatares e interfaz de Docker

-   `listar_avatares()` --- pública
-   `ruta_carpeta_avatar()` --- pública
-   \``VentanaAvatar` · **init**()\` --- interna
-   `_actualizar_capa_canvas()` --- interna
-   `cambiar_avatar()` --- pública
-   `_cargar()` --- interna
-   `_generar_cache_rotaciones()` --- interna
-   `_angulo_cacheado()` --- interna
-   `actualizar_mirada()` --- pública
-   `_animar_avatar()` --- interna
-   `hablar_iniciar()` --- pública
-   `hablar_detener()` --- pública
-   `_paso_boca()` --- interna
-   `_refrescar_capa_boca()` --- interna
-   `set_visible()` --- pública
-   `es_visible()` --- pública
-   `_iniciar_arrastre()` --- interna
-   `_arrastrar()` --- interna
-   \``DialogoDockerFaltante` · **init**()\` --- interna
-   `_cerrar()` --- interna

### 19. Burbuja flotante y diálogo de carga

-   `_parece_codigo_fuente()` --- interna
-   `__init__()` --- interna
-   `start()` --- pública
-   `stop()` --- pública
-   \``ClipboardWatcher` · \_bucle_vigilancia()\` --- interna
-   `_mostrar_burbuja()` --- interna
-   `_calcular_posicion_fija()` --- interna
-   `_crear_ventana_burbuja()` --- interna
-   `al_hacer_clic()` --- pública
-   `_cerrar_burbuja()` --- interna
-   \``DialogoCarga` · **init**()\` --- interna
-   `_centrar_sobre()` --- interna
-   `actualizar_progreso()` --- pública
-   `_aplicar()` --- interna
-   `cerrar()` --- pública

### 20. Arranque y DPI de Windows

-   `_activar_dpi_awareness()` --- interna
-   `iniciar_app()` --- pública

# 5. Referencia detallada

## 1. Verificación y reparación de código

**Ruta:** `Ruta no indicada en el material`\
**Funciones/métodos:** 4

**Dependencias que usa este módulo:** `re`, `requests`.

### 1. `extraer_codigo()`

**Tipo:** Función

**Firma**

``` python
 def extraer_codigo(mensaje: str):
```

**Qué hace**\
Busca bloques de código en formato markdown y extrae el lenguaje y el
contenido.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `compile()`, `n()`, `search()`,
`group()`, `lower()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Nota**\
Busca bloques de código en formato markdown y extrae el lenguaje y el
contenido.

------------------------------------------------------------------------

### 2. `_quitar_strings_y_comentarios()`

**Tipo:** Función interna

**Firma**

``` python
 def _quitar_strings_y_comentarios(codigo: str) -> str:
```

**Qué hace**\
Elimina comentarios y contenido de strings/chars para no contar llaves
dentro de literales.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `sub()`, `compile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `codigo: str`

**Nota**\
Elimina comentarios y contenido de strings/chars para no contar llaves
dentro de literales.

------------------------------------------------------------------------

### 3. `sugerir_ubicacion_llave_faltante()`

**Tipo:** Función

**Firma**

``` python
 def sugerir_ubicacion_llave_faltante(codigo: str, ancho_indentacion: int = 4) -> str:
```

**Qué hace**\
Heurística determinística (no depende del LLM): compara la profundidad
de anidamiento que sugiere la indentación de cada línea contra la
profundidad real medida contando llaves '{' y '}'. Cuando una línea que
abre un nuevo bloque (método/clase) tiene una profundidad esperada MENOR
a la profundidad real en ese punto, es señal de que falta una llave de
cierre justo antes. Funciona bien con código consistentemente indentado
(el caso típico de código formateado por un IDE). Si la indentación es
muy irregular, puede no detectar nada (devuelve cadena vacía) --- en ese
caso el LLM se queda solo con la salida cruda de Piston, como antes.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo: str`,
`ancho_indentacion: int = 4`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`determinística()`, `bloque()`, `indentado()`, `nada()`,
`_quitar_strings_y_comentarios()`, `split()`, `strip()`, `lstrip()`,
`match()`, `return()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `codigo: str` - `ancho_indentacion: int = 4`

**Funciones que usa o que están relacionadas**\
`_quitar_strings_y_comentarios()`.

**Nota**\
Heurística determinística (no depende del LLM): compara la profundidad
de anidamiento que sugiere la indentación de cada línea contra la
profundidad real medida contando llaves '{' y '}'. Cuando una línea que
abre un nuevo bloque (método/clase) tiene una profundidad esperada MENOR
a la profundidad real en ese punto, es señal de que falta una llave de
cierre justo antes. Funciona bien con código consistentemente indentado
(el caso típico de código formateado por un IDE). Si la indentación es
muy irregular, puede no detectar nada (devuelve cadena vacía) --- en ese
caso el LLM se queda solo con la salida cruda de Piston, como antes.

------------------------------------------------------------------------

### 4. `verificar_codigo()`

**Tipo:** Función

**Firma**

``` python
 def verificar_codigo(mensaje_usuario: str) -> str:
```

**Qué hace**\
Envía el código a Piston y devuelve la salida o los errores de
ejecución.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje_usuario: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en
`extraer_codigo()`, `Piston()`, `get()`, `post()`, `strip()`,
`salida()`, `compilación()`, `Estándar()`, `Errores()`, `campos()`.

**Qué modifica o toca**\
`red o recursos externos`, `procesos externos`, `registro por consola`.

**Parámetros** - `mensaje_usuario: str`

**Funciones que usa o que están relacionadas**\
`extraer_codigo()`.

**Nota**\
Envía el código a Piston y devuelve la salida o los errores de
ejecución.

------------------------------------------------------------------------

## 2. Gestión de perfiles y configuración

**Ruta:** `model/config_manager.py`\
**Funciones/métodos:** 12

**Dependencias que usa este módulo:** `json`, `os`, `utils.paths_utils`.

### 5. `_sanitizar_nombre()`

**Tipo:** Función interna

**Firma**

``` python
 def _sanitizar_nombre(nombre: str) -> str:
```

**Qué hace**\
Convierte el nombre de perfil que escribe el usuario en un nombre de
archivo seguro (sin caracteres raros, espacios -\> guion bajo).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `seguro()`, `join()`, `strip()`,
`isalnum()`, `in()`, `replace()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre: str`

**Nota**\
Convierte el nombre de perfil que escribe el usuario en un nombre de
archivo seguro (sin caracteres raros, espacios -\> guion bajo).

------------------------------------------------------------------------

### 6. `_ruta_perfil()`

**Tipo:** Función interna

**Firma**

``` python
 def _ruta_perfil(nombre: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `join()`, `_sanitizar_nombre()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre: str`

**Funciones que usa o que están relacionadas**\
`_sanitizar_nombre()`.

------------------------------------------------------------------------

### 7. `_migrar_config_vieja_si_hace_falta()`

**Tipo:** Función interna

**Firma**

``` python
 def _migrar_config_vieja_si_hace_falta():
```

**Qué hace**\
Migración desactivada: ya no se copia config.json del programa a
appdata. Si necesitas rescatar manualmente esos datos, hazlo a mano.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `makedirs()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

**Nota**\
Migración desactivada: ya no se copia config.json del programa a
appdata. Si necesitas rescatar manualmente esos datos, hazlo a mano.

------------------------------------------------------------------------

### 8. `listar_perfiles()`

**Tipo:** Función

**Firma**

``` python
 def listar_perfiles() -> list:
```

**Qué hace**\
Nombres de todos los perfiles disponibles, ordenados alfabeticamente.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `_migrar_config_vieja_si_hace_falta()`, `isdir()`,
`splitext()`, `listdir()`, `endswith()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_migrar_config_vieja_si_hace_falta()`.

**Nota**\
Nombres de todos los perfiles disponibles, ordenados alfabeticamente.

------------------------------------------------------------------------

### 9. `obtener_perfil_activo()`

**Tipo:** Función

**Firma**

``` python
 def obtener_perfil_activo() -> str:
```

**Qué hace**\
Nombre del perfil marcado como activo. Si no hay ninguno marcado (o el
marcado ya no existe), cae al primero disponible; si no hay ninguno,
crea 'default'.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `marcado()`,
`_migrar_config_vieja_si_hace_falta()`, `exists()`, `read()`, `strip()`,
`_ruta_perfil()`, `listar_perfiles()`, `establecer_perfil_activo()`,
`crear_perfil()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_migrar_config_vieja_si_hace_falta()`, `_ruta_perfil()`,
`listar_perfiles()`, `establecer_perfil_activo()`, `crear_perfil()`.

**Nota**\
Nombre del perfil marcado como activo. Si no hay ninguno marcado (o el
marcado ya no existe), cae al primero disponible; si no hay ninguno,
crea 'default'.

------------------------------------------------------------------------

### 10. `establecer_perfil_activo()`

**Tipo:** Función

**Firma**

``` python
 def establecer_perfil_activo(nombre: str) -> None:
```

**Qué hace**\
Establece o modifica un valor de configuración o estado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Apoya su trabajo en `write()`, `_sanitizar_nombre()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros** - `nombre: str`

**Funciones que usa o que están relacionadas**\
`_sanitizar_nombre()`.

------------------------------------------------------------------------

### 11. `cargar_configuracion()`

**Tipo:** Función

**Firma**

``` python
 def cargar_configuracion(perfil: str = None) -> dict:
```

**Qué hace**\
Carga la configuracion del perfil indicado, o del perfil activo si no se
especifica uno. El dict devuelto trae una clave interna '\_perfil' (no
se guarda en el json) para que guardar_configuracion() sepa a que perfil
pertenece sin que se la tengas que pasar siempre.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `perfil: str = None`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Apoya su trabajo en `guardar_configuracion()`,
`obtener_perfil_activo()`, `_ruta_perfil()`, `exists()`, `copy()`,
`load()`, `items()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros** - `perfil: str = None`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`, `obtener_perfil_activo()`, `_ruta_perfil()`.

**Nota**\
Carga la configuracion del perfil indicado, o del perfil activo si no se
especifica uno. El dict devuelto trae una clave interna '\_perfil' (no
se guarda en el json) para que guardar_configuracion() sepa a que perfil
pertenece sin que se la tengas que pasar siempre.

------------------------------------------------------------------------

### 12. `guardar_configuracion()`

**Tipo:** Función

**Firma**

``` python
 def guardar_configuracion(nueva_configuracion: dict, perfil: str = None) -> None:
```

**Qué hace**\
Guarda en el perfil indicado, o en el que trae marcado la propia config
('\_perfil'), o en el perfil activo como ultimo recurso.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`nueva_configuracion: dict`, `perfil: str = None`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Apoya su trabajo en `config()`, `get()`,
`obtener_perfil_activo()`, `makedirs()`, `items()`, `_ruta_perfil()`,
`dump()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros** - `nueva_configuracion: dict` - `perfil: str = None`

**Funciones que usa o que están relacionadas**\
`obtener_perfil_activo()`, `_ruta_perfil()`.

**Nota**\
Guarda en el perfil indicado, o en el que trae marcado la propia config
('\_perfil'), o en el perfil activo como ultimo recurso.

------------------------------------------------------------------------

### 13. `crear_perfil()`

**Tipo:** Función

**Firma**

``` python
 def crear_perfil(nombre: str, basado_en: dict = None) -> dict:
```

**Qué hace**\
Crea un perfil nuevo. Si basado_en se pasa (ej. la config actual), copia
esos valores -\> sirve tanto para 'nuevo perfil en blanco' como para
'duplicar perfil actual'.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`,
`basado_en: dict = None`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Apoya su trabajo en `pasa()`, `copy()`, `pop()`,
`guardar_configuracion()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre: str` - `basado_en: dict = None`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`.

**Nota**\
Crea un perfil nuevo. Si basado_en se pasa (ej. la config actual), copia
esos valores -\> sirve tanto para 'nuevo perfil en blanco' como para
'duplicar perfil actual'.

------------------------------------------------------------------------

### 14. `eliminar_perfil()`

**Tipo:** Función

**Firma**

``` python
 def eliminar_perfil(nombre: str) -> None:
```

**Qué hace**\
Borra el archivo del perfil. Si era el activo, activa otro (o crea
'default' si no queda ninguno).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `otro()`, `_ruta_perfil()`, `exists()`,
`remove()`, `obtener_perfil_activo()`, `_sanitizar_nombre()`,
`listar_perfiles()`, `establecer_perfil_activo()`, `crear_perfil()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros** - `nombre: str`

**Funciones que usa o que están relacionadas**\
`_ruta_perfil()`, `obtener_perfil_activo()`, `_sanitizar_nombre()`,
`listar_perfiles()`, `establecer_perfil_activo()`, `crear_perfil()`.

**Nota**\
Borra el archivo del perfil. Si era el activo, activa otro (o crea
'default' si no queda ninguno).

------------------------------------------------------------------------

### 15. `agregar_programa()`

**Tipo:** Función

**Firma**

``` python
 def agregar_programa(config: dict, nombre: str, ruta: str) -> dict:
```

**Qué hace**\
Agrega un elemento a la estructura de datos correspondiente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `config: dict`,
`nombre: str`, `ruta: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `lower()`, `setdefault()`,
`guardar_configuracion()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `config: dict` - `nombre: str` - `ruta: str`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`.

------------------------------------------------------------------------

### 16. `eliminar_programa()`

**Tipo:** Función

**Firma**

``` python
 def eliminar_programa(config: dict, nombre: str) -> dict:
```

**Qué hace**\
Elimina un elemento y actualiza el estado relacionado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `config: dict`,
`nombre: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `pop()`, `strip()`, `lower()`,
`guardar_configuracion()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `config: dict` - `nombre: str`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`.

------------------------------------------------------------------------

## 3. Constantes y selección de modelos

**Ruta:** `model/constantes.py`\
**Funciones/métodos:** 1

**Dependencias que usa este módulo:** `os`, `json`, `pathlib`.

### 17. `_cargar_config_modelos()`

**Tipo:** Función interna

**Firma**

``` python
 def _cargar_config_modelos():
```

**Qué hace**\
Lee config_modelos.json de AppData. Si no existe, lo crea con los
valores por defecto. Si existe pero está corrupto o le faltan claves,
rellena con default sin lanzar excepción (el arranque no debe fallar por
esto).

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Normaliza texto antes de algunas comparaciones o
búsquedas.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros**\
Ninguno.

**Nota**\
Lee config_modelos.json de AppData. Si no existe, lo crea con los
valores por defecto. Si existe pero está corrupto o le faltan claves,
rellena con default sin lanzar excepción (el arranque no debe fallar por
esto).

------------------------------------------------------------------------

## 4. Memoria persistente

**Ruta:** `model/memory_manager.py`\
**Funciones/métodos:** 10

**Dependencias que usa este módulo:** `json`, `os`, `re`, `threading`,
`utils.paths_utils`.

### 18. `cargar_memoria()`

**Tipo:** Función

**Firma**

``` python
 def cargar_memoria() -> dict:
```

**Qué hace**\
Carga información desde su almacenamiento o fuente configurada.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Apoya su trabajo en
`exists()`, `load()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 19. `guardar_memoria()`

**Tipo:** Función

**Firma**

``` python
 def guardar_memoria(memoria: dict) -> None:
```

**Qué hace**\
Guarda información de forma persistente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `memoria: dict`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `makedirs()`, `dirname()`, `dump()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros** - `memoria: dict`

------------------------------------------------------------------------

### 20. `_marcar_uso()`

**Tipo:** Función interna

**Firma**

``` python
 def _marcar_uso(memoria: dict, clave: str) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `memoria: dict`,
`clave: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `setdefault()`, `remove()`, `append()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `memoria: dict` - `clave: str`

------------------------------------------------------------------------

### 21. `_limitar_lista()`

**Tipo:** Función interna

**Firma**

``` python
 def _limitar_lista(lista: list, tope: int) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `lista: list`,
`tope: int`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `lista: list` - `tope: int`

------------------------------------------------------------------------

### 22. `_agregar_a_lista_con_tope()`

**Tipo:** Función interna

**Firma**

``` python
 def _agregar_a_lista_con_tope(memoria: dict, clave: str, valor: str, tope: int) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `memoria: dict`,
`clave: str`, `valor: str`, `tope: int`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `append()`,
`_limitar_lista()`, `_marcar_uso()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `memoria: dict` - `clave: str` - `valor: str` -
`tope: int`

**Funciones que usa o que están relacionadas**\
`_limitar_lista()`, `_marcar_uso()`.

------------------------------------------------------------------------

### 23. `_podar_memoria_si_excede()`

**Tipo:** Función interna

**Firma**

``` python
 def _podar_memoria_si_excede(memoria: dict) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `memoria: dict`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `keys()`, `get()`, `pop()`, `remove()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `memoria: dict`

------------------------------------------------------------------------

### 24. `agregar_nota()`

**Tipo:** Función

**Firma**

``` python
 def agregar_nota(clave: str, valor: str) -> dict:
```

**Qué hace**\
Agrega un elemento a la estructura de datos correspondiente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `clave: str`,
`valor: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `cargar_memoria()`, `strip()`,
`lower()`, `append()`, `_marcar_uso()`, `_podar_memoria_si_excede()`,
`guardar_memoria()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `clave: str` - `valor: str`

**Funciones que usa o que están relacionadas**\
`cargar_memoria()`, `_marcar_uso()`, `_podar_memoria_si_excede()`,
`guardar_memoria()`.

------------------------------------------------------------------------

### 25. `eliminar_nota()`

**Tipo:** Función

**Firma**

``` python
 def eliminar_nota(clave: str) -> dict:
```

**Qué hace**\
Elimina un elemento y actualiza el estado relacionado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `clave: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `cargar_memoria()`, `strip()`,
`lower()`, `pop()`, `get()`, `remove()`, `guardar_memoria()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `clave: str`

**Funciones que usa o que están relacionadas**\
`cargar_memoria()`, `guardar_memoria()`.

------------------------------------------------------------------------

### 26. `extraer_y_guardar()`

**Tipo:** Función

**Firma**

``` python
 def extraer_y_guardar(mensaje: str) -> dict:
```

**Qué hace**\
Extrae información útil a partir de una entrada de texto o datos.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`lower()`, `cargar_memoria()`, `search()`, `b()`, `sub()`, `strip()`,
`items()`, `group()`, `get()`, `_marcar_uso()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`cargar_memoria()`, `_marcar_uso()`.

------------------------------------------------------------------------

### 27. `formatear_memoria_para_prompt()`

**Tipo:** Función

**Firma**

``` python
 def formatear_memoria_para_prompt(memoria: dict, nombre_usuario: str = "") -> str:
```

**Qué hace**\
Convierte datos internos a un formato listo para mostrar o consumir.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `memoria: dict`,
`nombre_usuario: str = "Usuario"`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `USUARIO()`, `keys()`, `get()`, `join()`, `Dinámicas()`,
`startswith()`, `split()`, `append()`, `Mascota()`, `viejas()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `memoria: dict` - `nombre_usuario: str = ""`

------------------------------------------------------------------------

## 5. Gestión de tareas

**Ruta:** `model/task_manager.py`\
**Funciones/métodos:** 6

**Dependencias que usa este módulo:** `json`, `os`, `time`, `threading`,
`utils.paths_utils`.

### 28. `cargar_tareas()`

**Tipo:** Función

**Firma**

``` python
 def cargar_tareas() -> list:
```

**Qué hace**\
Carga información desde su almacenamiento o fuente configurada.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Apoya su trabajo en
`exists()`, `load()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 29. `guardar_tareas()`

**Tipo:** Función

**Firma**

``` python
 def guardar_tareas(tareas: list):
```

**Qué hace**\
Guarda información de forma persistente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `tareas: list`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `makedirs()`, `dirname()`, `dump()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`.

**Parámetros** - `tareas: list`

------------------------------------------------------------------------

### 30. `agregar_tarea()`

**Tipo:** Función

**Firma**

``` python
 def agregar_tarea(descripcion: str, timestamp_limite: float):
```

**Qué hace**\
Agrega un elemento a la estructura de datos correspondiente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `descripcion: str`,
`timestamp_limite: float`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `cargar_tareas()`, `append()`,
`guardar_tareas()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `descripcion: str` - `timestamp_limite: float`

**Funciones que usa o que están relacionadas**\
`cargar_tareas()`, `guardar_tareas()`.

------------------------------------------------------------------------

### 31. `obtener_tareas_vencidas()`

**Tipo:** Función

**Firma**

``` python
 def obtener_tareas_vencidas() -> list:
```

**Qué hace**\
Obtiene un dato o estado calculado por el módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `cargar_tareas()`, `get()`, `append()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`cargar_tareas()`.

------------------------------------------------------------------------

### 32. `marcar_notificada()`

**Tipo:** Función

**Firma**

``` python
 def marcar_notificada(id_tarea: int):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `id_tarea: int`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `cargar_tareas()`, `guardar_tareas()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `id_tarea: int`

**Funciones que usa o que están relacionadas**\
`cargar_tareas()`, `guardar_tareas()`.

------------------------------------------------------------------------

### 33. `formatear_pendientes_texto()`

**Tipo:** Función

**Firma**

``` python
 def formatear_pendientes_texto() -> str:
```

**Qué hace**\
Convierte datos internos a un formato listo para mostrar o consumir.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `cargar_tareas()`, `get()`, `strftime()`, `localtime()`,
`append()`, `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`cargar_tareas()`.

------------------------------------------------------------------------

## 6. Entrada de voz

**Ruta:** `controller/voice_input.py`\
**Funciones/métodos:** 23

**Dependencias que usa este módulo:** `os`, `threading`, `collections`,
`inspect`, `difflib`, `numpy as np`, `re`, `model.config_manager`,
`services.voice.voice_model_downloader`.

### 34. `_callback_audio()`

**Tipo:** Función interna

**Firma**

``` python
 def _callback_audio(indata, _frames, _time_info, _status):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indata`, `_frames`,
`_time_info`, `_status`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Usa
bloques `with` para gestionar recursos de forma controlada. - Protege
parte del estado compartido frente a accesos simultáneos. - Apoya su
trabajo en `copy()`, `append()`, `popleft()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indata` - `_frames` - `_time_info` - `_status`

------------------------------------------------------------------------

### 35. `precalentar_microfono()`

**Tipo:** Función

**Firma**

``` python
 def precalentar_microfono() -> None:
```

**Qué hace**\
Abre el stream de audio de una vez, ANTES de que el usuario use el
micrófono por primera vez. Pensado para llamarse en un hilo de fondo al
arrancar la app.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Apoya su trabajo en
`InputStream()`, `start()`.

**Qué modifica o toca**\
`registro por consola`, `micrófono/audio`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`start()`.

**Nota**\
Abre el stream de audio de una vez, ANTES de que el usuario use el
micrófono por primera vez. Pensado para llamarse en un hilo de fondo al
arrancar la app.

------------------------------------------------------------------------

### 36. `iniciar_grabacion()`

**Tipo:** Función

**Firma**

``` python
def iniciar_grabacion() -> None:
```

**Qué hace**\
Inicia un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `precalentar_microfono()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`precalentar_microfono()`.

------------------------------------------------------------------------

### 37. `detener_grabacion()`

**Tipo:** Función

**Firma**

``` python
 def detener_grabacion() -> np.ndarray:
```

**Qué hace**\
Detiene un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`np.ndarray`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `array()`, `concatenate()`,
`flatten()`, `VOZ()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 38. `_extraer_huella()`

**Tipo:** Función interna

**Firma**

``` python
def _extraer_huella(audio: np.ndarray) -> np.ndarray:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `audio: np.ndarray`.

**Qué devuelve**\
`np.ndarray`.

**Cómo funciona** - Apoya su trabajo en `mfcc()`, `mean()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `audio: np.ndarray`

------------------------------------------------------------------------

### 39. `_similitud_coseno()`

**Tipo:** Función interna

**Firma**

``` python
 def _similitud_coseno(a: np.ndarray, b: np.ndarray) -> float:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `a: np.ndarray`,
`b: np.ndarray`.

**Qué devuelve**\
`float`.

**Cómo funciona** - Apoya su trabajo en `dot()`, `norm()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `a: np.ndarray` - `b: np.ndarray`

------------------------------------------------------------------------

### 40. `enrolar_voz_usuario()`

**Tipo:** Función

**Firma**

``` python
 def enrolar_voz_usuario(segundos: float = 6.0) -> bool:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `segundos: float = 6.0`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`rec()`, `wait()`, `_extraer_huella()`, `flatten()`, `makedirs()`,
`dirname()`, `save()`.

**Qué modifica o toca**\
`archivos/carpetas`, `registro por consola`, `datos NumPy`,
`micrófono/audio`.

**Parámetros** - `segundos: float = 6.0`

**Funciones que usa o que están relacionadas**\
`_extraer_huella()`.

------------------------------------------------------------------------

### 41. `_es_voz_del_usuario()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_voz_del_usuario(audio: np.ndarray):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `audio: np.ndarray`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `isfile()`, `load()`,
`_extraer_huella()`, `_similitud_coseno()`, `TRANSCRIPCION()`, `real()`,
`sí()`, `similitud()`, `_sugerir_correccion_vocabulario()`,
`amplitud()`.

**Qué modifica o toca**\
`registro por consola`, `datos NumPy`.

**Parámetros** - `audio: np.ndarray`

**Funciones que usa o que están relacionadas**\
`_extraer_huella()`, `_similitud_coseno()`,
`_sugerir_correccion_vocabulario()`.

------------------------------------------------------------------------

### 42. `_quitar_nombre_ia_duplicado()`

**Tipo:** Función interna

**Firma**

``` python
 def _quitar_nombre_ia_duplicado(texto: str, nombre_ia: str) -> str:
```

**Qué hace**\
Si el nombre de la IA aparece más de una vez en la misma transcripción,
se asume que la(s) repetición(es) son alucinación del sesgo de
reconocimiento (ver hotwords arriba) y se quitan, dejando solo la
primera aparición (el vocativo real, ej. 'Hola Zerai').

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`nombre_ia: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`la()`, `repetición()`, `reconocimiento()`, `aparición()`, `compile()`,
`escape()`, `finditer()`, `reversed()`, `start()`, `end()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `nombre_ia: str`

**Funciones que usa o que están relacionadas**\
`start()`.

**Nota**\
Si el nombre de la IA aparece más de una vez en la misma transcripción,
se asume que la(s) repetición(es) son alucinación del sesgo de
reconocimiento (ver hotwords arriba) y se quitan, dejando solo la
primera aparición (el vocativo real, ej. 'Hola Zerai').

------------------------------------------------------------------------

### 43. `_construir_kwargs_transcribe_extra()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_kwargs_transcribe_extra(modelo) -> dict:
```

**Qué hace**\
Detecta en tiempo de ejecución qué parámetros anti-repetición /
anti-alucinación soporta la versión instalada de faster-whisper
(repetition_penalty, no_repeat_ngram_size,
hallucination_silence_threshold -- se agregaron en versiones
relativamente recientes de la librería). Se usa inspect en vez de asumir
una versión fija para no romper en instalaciones más viejas que todavía
no los exponen (ver BUG #8): en ese caso, simplemente no se agregan y
todo sigue funcionando como antes, sin lanzar TypeError por un kwarg
desconocido.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `modelo`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`whisper()`, `exponen()`, `signature()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `modelo`

**Nota**\
Detecta en tiempo de ejecución qué parámetros anti-repetición /
anti-alucinación soporta la versión instalada de faster-whisper
(repetition_penalty, no_repeat_ngram_size,
hallucination_silence_threshold -- se agregaron en versiones
relativamente recientes de la librería). Se usa inspect en vez de asumir
una versión fija para no romper en instalaciones más viejas que todavía
no los exponen (ver BUG #8): en ese caso, simplemente no se agregan y
todo sigue funcionando como antes, sin lanzar TypeError por un kwarg
desconocido.

------------------------------------------------------------------------

### 44. `_transcribir()`

**Tipo:** Función interna

**Firma**

``` python
 def _transcribir(audio: np.ndarray) -> dict:
```

**Qué hace**\
Devuelve un dict con: - texto: la transcripción completa - palabras:
lista de (texto_palabra, probabilidad, indice) para CADA palabra, para
poder marcar cuáles fueron dudosas. - nombre_ia: el nombre_ia del perfil
activo en el momento de la transcripción, para que
identificar_palabra_dudosa() pueda excluirlo del pool de candidatas a
"dudosa" sin tener que recargar la config.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `audio: np.ndarray`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `de()`, `identificar_palabra_dudosa()`,
`obtener_modelo()`, `descargar_modelo_voz()`, `proyecto()`,
`MAX_HOTWORDS_ACTIVOS()`, `cargar_configuracion()`, `get()`, `strip()`,
`lower()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `audio: np.ndarray`

**Funciones que usa o que están relacionadas**\
`identificar_palabra_dudosa()`, `obtener_modelo()`,
`descargar_modelo_voz()`, `cargar_configuracion()`.

**Nota**\
Devuelve un dict con: - texto: la transcripción completa - palabras:
lista de (texto_palabra, probabilidad, indice) para CADA palabra, para
poder marcar cuáles fueron dudosas. - nombre_ia: el nombre_ia del perfil
activo en el momento de la transcripción, para que
identificar_palabra_dudosa() pueda excluirlo del pool de candidatas a
"dudosa" sin tener que recargar la config.

------------------------------------------------------------------------

### 45. `identificar_palabra_dudosa()`

**Tipo:** Función

**Firma**

``` python
 def identificar_palabra_dudosa(resultado_transcripcion: dict) -> dict | None:
```

**Qué hace**\
De todas las palabras transcritas, devuelve la de MENOR confianza si
está por debajo del umbral -- o, si el promedio de confianza de TODA la
transcripción es muy bajo, devuelve la transcripción completa como
"dudosa" (con la palabra de menor probabilidad como referencia).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`resultado_transcripcion: dict`.

**Qué devuelve**\
`dict | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`, `lower()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `resultado_transcripcion: dict`

**Nota**\
De todas las palabras transcritas, devuelve la de MENOR confianza si
está por debajo del umbral -- o, si el promedio de confianza de TODA la
transcripción es muy bajo, devuelve la transcripción completa como
"dudosa" (con la palabra de menor probabilidad como referencia).

------------------------------------------------------------------------

### 46. `_es_termino_forzado()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_termino_forzado(p: dict) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `p: dict`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `lower()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `p: dict`

------------------------------------------------------------------------

### 47. `_marcar_si_fantasma()`

**Tipo:** Función interna

**Firma**

``` python
 def _marcar_si_fantasma(candidata: dict) -> dict:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `candidata: dict`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `lower()`, `baja()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `candidata: dict`

------------------------------------------------------------------------

### 48. `_sugerir_correccion_vocabulario()`

**Tipo:** Función interna

**Firma**

``` python
 def _sugerir_correccion_vocabulario(palabra_dudosa: str, vocabulario: list, nombre_ia: str) -> str | None:
```

**Qué hace**\
BUG #6: cuando una palabra sale marcada como dudosa, busca si se PARECE
(por similitud de texto, proxy barato de similitud fonética) a algún
término ya conocido -- nombre_ia o vocabulario_extra -- para poder
precargar esa sugerencia en el cuadro de confirmación en vez de la
transcripción cruda tal cual salió de Whisper.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `palabra_dudosa: str`,
`vocabulario: list`, `nombre_ia: str`.

**Qué devuelve**\
`str | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`PARECE()`, `strip()`, `lower()`, `append()`, `SequenceMatcher()`,
`ratio()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `palabra_dudosa: str` - `vocabulario: list` -
`nombre_ia: str`

**Nota**\
BUG #6: cuando una palabra sale marcada como dudosa, busca si se PARECE
(por similitud de texto, proxy barato de similitud fonética) a algún
término ya conocido -- nombre_ia o vocabulario_extra -- para poder
precargar esa sugerencia en el cuadro de confirmación en vez de la
transcripción cruda tal cual salió de Whisper.

------------------------------------------------------------------------

### 49. `guardar_correccion_vocabulario()`

**Tipo:** Función

**Firma**

``` python
 def guardar_correccion_vocabulario(palabra_corregida: str) -> None:
```

**Qué hace**\
Cuando el usuario corrige una palabra dudosa, la agrega al
vocabulario_extra del perfil activo para que la próxima vez esté en
hotwords y sea reconocida directamente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `palabra_corregida: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `cargar_configuracion()`,
`get()`, `lower()`, `append()`, `guardar_configuracion()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `palabra_corregida: str`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `guardar_configuracion()`.

**Nota**\
Cuando el usuario corrige una palabra dudosa, la agrega al
vocabulario_extra del perfil activo para que la próxima vez esté en
hotwords y sea reconocida directamente.

------------------------------------------------------------------------

### 50. `agregar_terminos_vocabulario()`

**Tipo:** Función

**Firma**

``` python
 def agregar_terminos_vocabulario(terminos: list[str]) -> None:
```

**Qué hace**\
Precarga de vocabulario PROACTIVA (no reactiva).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `terminos: list[str]`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`PROACTIVA()`, `cargar_configuracion()`, `get()`, `lower()`, `strip()`,
`append()`, `guardar_configuracion()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `terminos: list[str]`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `guardar_configuracion()`.

**Nota**\
Precarga de vocabulario PROACTIVA (no reactiva).

------------------------------------------------------------------------

### 51. `_corregir_nombre_asistente()`

**Tipo:** Función interna

**Firma**

``` python
 def _corregir_nombre_asistente(texto: str, nombre_ia: str) -> str:
```

**Qué hace**\
Red de seguridad extra: aunque hotwords ayuda, Whisper a veces igual
transcribe algo fonéticamente parecido al nombre de la IA en vez del
nombre real.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`nombre_ia: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `split()`, `lower()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `nombre_ia: str`

**Nota**\
Red de seguridad extra: aunque hotwords ayuda, Whisper a veces igual
transcribe algo fonéticamente parecido al nombre de la IA en vez del
nombre real.

------------------------------------------------------------------------

### 52. `_limpiar()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar(p: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `p: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`strip()`, `SequenceMatcher()`, `lower()`, `ratio()`, `lstrip()`,
`rstrip()`, `append()`, `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `p: str`

------------------------------------------------------------------------

### 53. `procesar_audio()`

**Tipo:** Función

**Firma**

``` python
def procesar_audio(audio: np.ndarray) -> dict:
```

**Qué hace**\
Ahora devuelve un dict en vez de un string plano, para que la UI sepa si
necesita pedir confirmación antes de enviar el mensaje. Formato de
retorno: {"estado": "listo", "texto": "..."} -\> enviar directo
{"estado": "confirmar", "texto": "...", "palabra_dudosa": "...",
"sugerencia": "..." \| None, "posible_fantasma": bool} -\> mostrar
cuadro de confirmación. "sugerencia" (BUG #6) es un término del
vocabulario aprendido que se parece a la palabra dudosa -- si no es
None, la UI puede precargarlo en vez de la transcripción cruda.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `audio: np.ndarray`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Protege parte del estado compartido frente a accesos
simultáneos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `_transcribir()`,
`identificar_palabra_dudosa()`, `_es_voz_del_usuario()`,
`cargar_configuracion()`, `get()`, `strip()`,
`_sugerir_correccion_vocabulario()`, `mano()`, `WhisperModel()`,
`AppData()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `audio: np.ndarray`

**Funciones que usa o que están relacionadas**\
`_transcribir()`, `identificar_palabra_dudosa()`,
`_es_voz_del_usuario()`, `cargar_configuracion()`,
`_sugerir_correccion_vocabulario()`.

**Nota**\
Ahora devuelve un dict en vez de un string plano, para que la UI sepa si
necesita pedir confirmación antes de enviar el mensaje. Formato de
retorno: {"estado": "listo", "texto": "..."} -\> enviar directo
{"estado": "confirmar", "texto": "...", "palabra_dudosa": "...",
"sugerencia": "..." \| None, "posible_fantasma": bool} -\> mostrar
cuadro de confirmación. "sugerencia" (BUG #6) es un término del
vocabulario aprendido que se parece a la palabra dudosa -- si no es
None, la UI puede precargarlo en vez de la transcripción cruda.

------------------------------------------------------------------------

### 54. `modelo_ya_existe()`

**Tipo:** Función

**Firma**

``` python
 def modelo_ya_existe() -> bool:
```

**Qué hace**\
Intenta cargar el modelo SOLO desde caché local (sin tocar internet). Si
funciona, ya está descargado Y de paso lo dejamos cacheado en memoria
para no cargarlo dos veces.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Aprovecha o actualiza una
caché para evitar trabajo repetido.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

**Nota**\
Intenta cargar el modelo SOLO desde caché local (sin tocar internet). Si
funciona, ya está descargado Y de paso lo dejamos cacheado en memoria
para no cargarlo dos veces.

------------------------------------------------------------------------

### 55. `descargar_modelo_voz()`

**Tipo:** Función

**Firma**

``` python
 def descargar_modelo_voz(callback_progreso=None) -> None:
```

**Qué hace**\
Descarga (si hace falta) y carga el modelo de Whisper en memoria. A
diferencia del zip de Vosk, aquí no hay un porcentaje exacto fácil de
obtener (la librería descarga varios archivos internamente), así que
callback_progreso se usa en modo "indeterminado": solo se llama una vez
al inicio con un mensaje, para que la UI muestre una barra animada en
vez de congelarse sin explicación.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `callback_progreso=None`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Apoya su trabajo en
`Descarga()`, `obtener()`, `modelo_ya_existe()`, `callback_progreso()`,
`makedirs()`, `WhisperModel()`, `ErrorDescargaModelo()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros** - `callback_progreso=None`

**Funciones que usa o que están relacionadas**\
`modelo_ya_existe()`.

**Nota**\
Descarga (si hace falta) y carga el modelo de Whisper en memoria. A
diferencia del zip de Vosk, aquí no hay un porcentaje exacto fácil de
obtener (la librería descarga varios archivos internamente), así que
callback_progreso se usa en modo "indeterminado": solo se llama una vez
al inicio con un mensaje, para que la UI muestre una barra animada en
vez de congelarse sin explicación.

------------------------------------------------------------------------

### 56. `obtener_modelo()`

**Tipo:** Función

**Firma**

``` python
 def obtener_modelo():
```

**Qué hace**\
Devuelve el WhisperModel ya cargado. Asume que modelo_ya_existe() o
descargar_modelo_voz() ya corrieron antes (voice_input.py se encarga de
eso).

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `modelo_ya_existe()`,
`descargar_modelo_voz()`, `antes()`, `ErrorDescargaModelo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`modelo_ya_existe()`, `descargar_modelo_voz()`.

**Nota**\
Devuelve el WhisperModel ya cargado. Asume que modelo_ya_existe() o
descargar_modelo_voz() ya corrieron antes (voice_input.py se encarga de
eso).

------------------------------------------------------------------------

## 7. Salida de voz y Piper

**Ruta:** `services/voice/voice_output.py`\
**Funciones/métodos:** 16

**Dependencias que usa este módulo:** `os`, `re`, `shutil`, `tarfile`,
`tempfile`, `zipfile`, `subprocess`, `threading`, `queue`,
`urllib.request`, `utils.paths_utils`.

### 57. `_descargar_voz_default()`

**Tipo:** Función interna

**Firma**

``` python
 def _descargar_voz_default():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `mkstemp()`, `close()`,
`urlretrieve()`, `extractall()`, `exists()`, `remove()`, `Lock()`,
`Queue()`, `Event()`.

**Qué modifica o toca**\
`archivos/carpetas`, `red o recursos externos`, `hilos/eventos`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 58. `establecer_callbacks_animacion()`

**Tipo:** Función

**Firma**

``` python
 def establecer_callbacks_animacion(on_inicio=None, on_fin=None):
```

**Qué hace**\
on_inicio() se llama justo antes de reproducir el audio, on_fin()
siempre después (incluso si hubo error), para que la boca del avatar
nunca se quede abierta a medias.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `on_inicio=None`,
`on_fin=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `on_inicio()`, `on_fin()`,
`después()`, `compile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `on_inicio=None` - `on_fin=None`

**Nota**\
on_inicio() se llama justo antes de reproducir el audio, on_fin()
siempre después (incluso si hubo error), para que la boca del avatar
nunca se quede abierta a medias.

------------------------------------------------------------------------

### 59. `_limpiar_para_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_para_voz(texto: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `strip()`, `VOCES()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 60. `listar_voces_disponibles()`

**Tipo:** Función

**Firma**

``` python
def listar_voces_disponibles() -> list:
```

**Qué hace**\
Nombres (sin extensión) de todas las voces .onnx en la carpeta de voces,
ordenados alfabéticamente.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `Nombres()`, `isdir()`, `splitext()`,
`listdir()`, `endswith()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

**Nota**\
Nombres (sin extensión) de todas las voces .onnx en la carpeta de voces,
ordenados alfabéticamente.

------------------------------------------------------------------------

### 61. `ruta_voz()`

**Tipo:** Función

**Firma**

``` python
 def ruta_voz(nombre_voz: str) -> str:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_voz: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_voz: str`

------------------------------------------------------------------------

### 62. `voz_existe()`

**Tipo:** Función

**Firma**

``` python
 def voz_existe(nombre_voz: str) -> bool:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_voz: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `exists()`, `ruta_voz()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_voz: str`

**Funciones que usa o que están relacionadas**\
`ruta_voz()`.

------------------------------------------------------------------------

### 63. `asegurar_piper_y_voz_default()`

**Tipo:** Función

**Firma**

``` python
def asegurar_piper_y_voz_default(callback_progreso=None) -> bool:
```

**Qué hace**\
Llamar en un hilo de fondo. Descarga el motor Piper si falta y, si la
carpeta de voces está vacía, descarga una voz en español por defecto.
Idempotente y a prueba de llamadas concurrentes (varias pestañas pueden
dispararla a la vez al arrancar).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `callback_progreso=None`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Apoya su trabajo en
`concurrentes()`, `makedirs()`, `exists()`, `_avisar()`, `voz()`,
`_descargar_y_extraer_piper()`, `listar_voces_disponibles()`,
`_descargar_voz_default()`.

**Qué modifica o toca**\
`archivos/carpetas`, `reproducción/síntesis de voz`.

**Parámetros** - `callback_progreso=None`

**Funciones que usa o que están relacionadas**\
`_avisar()`, `_descargar_y_extraer_piper()`,
`listar_voces_disponibles()`, `_descargar_voz_default()`.

**Nota**\
Llamar en un hilo de fondo. Descarga el motor Piper si falta y, si la
carpeta de voces está vacía, descarga una voz en español por defecto.
Idempotente y a prueba de llamadas concurrentes (varias pestañas pueden
dispararla a la vez al arrancar).

------------------------------------------------------------------------

### 64. `_avisar()`

**Tipo:** Función interna

**Firma**

``` python
 def _avisar(callback, texto):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `callback`, `texto`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`callback()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `callback` - `texto`

------------------------------------------------------------------------

### 65. `_descargar_y_extraer_piper()`

**Tipo:** Función interna

**Firma**

``` python
 def _descargar_y_extraer_piper():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Usa
bloques `with` para gestionar recursos de forma controlada. - Apoya su
trabajo en `mkstemp()`, `close()`, `urlretrieve()`, `ZipFile()`,
`extractall()`, `exists()`, `remove()`, `join()`, `isdir()`,
`listdir()`.

**Qué modifica o toca**\
`archivos/carpetas`, `red o recursos externos`,
`reproducción/síntesis de voz`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 66. `descargar_voz_por_url()`

**Tipo:** Función

**Firma**

``` python
 def descargar_voz_por_url(nombre_voz: str, url_onnx: str, url_json: str, callback_progreso=None) -> bool:
```

**Qué hace**\
Para agregar voces nuevas desde la UI: descarga el par .onnx +
.onnx.json a la carpeta de voces con el nombre dado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_voz: str`,
`url_onnx: str`, `url_json: str`, `callback_progreso=None`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`makedirs()`, `_avisar()`, `urlretrieve()`, `ruta_voz()`.

**Qué modifica o toca**\
`archivos/carpetas`, `red o recursos externos`.

**Parámetros** - `nombre_voz: str` - `url_onnx: str` - `url_json: str` -
`callback_progreso=None`

**Funciones que usa o que están relacionadas**\
`_avisar()`, `ruta_voz()`.

**Nota**\
Para agregar voces nuevas desde la UI: descarga el par .onnx +
.onnx.json a la carpeta de voces con el nombre dado.

------------------------------------------------------------------------

### 67. `voz_por_defecto_disponible()`

**Tipo:** Función

**Firma**

``` python
def voz_por_defecto_disponible() -> str:
```

**Qué hace**\
Primera voz disponible en la carpeta (alfabéticamente), o None.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `carpeta()`,
`listar_voces_disponibles()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`listar_voces_disponibles()`.

**Nota**\
Primera voz disponible en la carpeta (alfabéticamente), o None.

------------------------------------------------------------------------

### 68. `hablar()`

**Tipo:** Función

**Firma**

``` python
 def hablar(texto: str, nombre_voz: str = None, velocidad: float = 1.0, tono: float = 0.0):
```

**Qué hace**\
velocidad: 1.0 = normal, \<1.0 = más lento, \>1.0 = más rápido. tono:
semitonos a desplazar (positivo = más agudo, negativo = más grave).
Ambos vienen normalmente de config\['voz_velocidad'\] y
config\['voz_tono'\] del perfil activo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`nombre_voz: str = None`, `velocidad: float = 1.0`, `tono: float = 0.0`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `desplazar()`, `_limpiar_para_voz()`,
`voz_existe()`, `voz_por_defecto_disponible()`, `put()`,
`_asegurar_hilo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `nombre_voz: str = None` -
`velocidad: float = 1.0` - `tono: float = 0.0`

**Funciones que usa o que están relacionadas**\
`_limpiar_para_voz()`, `voz_existe()`, `voz_por_defecto_disponible()`,
`_asegurar_hilo()`.

**Nota**\
velocidad: 1.0 = normal, \<1.0 = más lento, \>1.0 = más rápido. tono:
semitonos a desplazar (positivo = más agudo, negativo = más grave).
Ambos vienen normalmente de config\['voz_velocidad'\] y
config\['voz_tono'\] del perfil activo.

------------------------------------------------------------------------

### 69. `detener_habla()`

**Tipo:** Función

**Firma**

``` python
 def detener_habla():
```

**Qué hace**\
Detiene un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Apoya su trabajo en `clear()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 70. `_asegurar_hilo()`

**Tipo:** Función interna

**Firma**

``` python
 def _asegurar_hilo():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `is_alive()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`start()`.

------------------------------------------------------------------------

### 71. `_aplicar_tono()`

**Tipo:** Función interna

**Firma**

``` python
 def _aplicar_tono(ruta_wav_original: str, semitonos: float) -> str:
```

**Qué hace**\
Desplaza el tono N semitonos SIN cambiar la duración, usando ffmpeg
(asetrate + atempo inverso). Si no hay ffmpeg instalado en el PATH, o el
tono es 0, devuelve la ruta original sin tocar -- el tono es un extra,
nunca debe romper la reproducción si falta la herramienta.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `ruta_wav_original: str`,
`semitonos: float`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`ffmpeg()`, `which()`, `mkstemp()`, `close()`, `run()`, `exists()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros** - `ruta_wav_original: str` - `semitonos: float`

**Nota**\
Desplaza el tono N semitonos SIN cambiar la duración, usando ffmpeg
(asetrate + atempo inverso). Si no hay ffmpeg instalado en el PATH, o el
tono es 0, devuelve la ruta original sin tocar -- el tono es un extra,
nunca debe romper la reproducción si falta la herramienta.

------------------------------------------------------------------------

### 72. `_bucle_habla()`

**Tipo:** Función interna

**Firma**

``` python
 def _bucle_habla():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `get()`, `exists()`, `clear()`,
`mkstemp()`, `close()`, `run()`, `ruta_voz()`, `encode()`, `decode()`,
`is_set()`.

**Qué modifica o toca**\
`archivos/carpetas`, `procesos externos`, `registro por consola`,
`reproducción/síntesis de voz`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`ruta_voz()`.

------------------------------------------------------------------------

## 8. Agente principal de IA

**Ruta:** `services/ai_agent.py`\
**Funciones/métodos:** 37

**Dependencias que usa este módulo:** `re`, `threading`, `difflib`,
`time`, `requests`, `collections`, `langchain_ollama`,
`langchain_core.messages`, `utils.system_tools`, `services.web_search`,
`model.config_manager`, `model.memory_manager`, `model.code_verifier`,
`services.gender_corrector`.

### 73. `_quitar_etiqueta_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _quitar_etiqueta_voz(mensaje: str) -> str:
```

**Qué hace**\
Quita del final del mensaje la marca automática de identidad de voz que
añade el procesamiento de audio. La marca usa formatos como
`*(Estás hablando con <nombre_usuario>)*` o
`*(Quien te habla NO es <nombre_usuario>)*`.

No procesa etiquetas con formato `[VOICE:...]`; ese formato no pertenece a
esta función.

**Cómo se usa**\
Se aplica a la copia del mensaje que va a analizar el agente, para que la
marca de identidad no interfiera con la detección de intención ni con las
consultas de búsqueda.

**Qué devuelve**\
`str`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `strip()`, `mensaje()`,
`obtener_contexto_factual()`, `resultado()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`obtener_contexto_factual()`.

------------------------------------------------------------------------

### 74. `_quitar_saludo_vocativo()`

**Tipo:** Función interna

**Firma**

``` python
def _quitar_saludo_vocativo(texto: str, nombre_ia: str) -> str:
```

**Qué hace**\
Quita saludos/vocativos al INICIO del mensaje (ej. 'Hola Zerai,',
'Zerai,', 'Hola Zerai.') -- igual que \_quitar_etiqueta_voz limpia el
final, esta limpia el arranque. El nombre_ia es dinámico por perfil,
nunca hardcodeado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`nombre_ia: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `mensaje()`, `strip()`, `compile()`,
`escape()`, `sub()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `nombre_ia: str`

**Nota**\
Quita saludos/vocativos al INICIO del mensaje (ej. 'Hola Zerai,',
'Zerai,', 'Hola Zerai.') -- igual que \_quitar_etiqueta_voz limpia el
final, esta limpia el arranque. El nombre_ia es dinámico por perfil,
nunca hardcodeado.

------------------------------------------------------------------------

### 75. `_extraer_descripcion_visual()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_descripcion_visual(mensaje: str) -> str:
```

**Qué hace**\
Saca el texto crudo que devolvió el modelo de visión (VLM) desde el
marcador que arma image_vision.py, sin las instrucciones de alrededor
que van dirigidas a Gemma.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `visión()`, `search()`, `group()`,
`strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Nota**\
Saca el texto crudo que devolvió el modelo de visión (VLM) desde el
marcador que arma image_vision.py, sin las instrucciones de alrededor
que van dirigidas a Gemma.

------------------------------------------------------------------------

### 76. `_responder_descripcion_imagen()`

**Tipo:** Función interna

**Firma**

``` python
 def _responder_descripcion_imagen(mensaje_usuario: str, nombre: str, nombre_usuario: str, personalidad: str, tono: str) -> str:
```

**Qué hace**\
Turno dedicado para cuando el usuario comparte una imagen. En vez de
pasar por la instrucción de personalidad completa con temperatura normal
(0.7) -- que invitaba a Gemma a divagar o inventar detalles que la
imagen no tenía -- aquí se le pide ÚNICAMENTE traducir/relatar al
español la descripción objetiva que ya generó el modelo de visión, con
temperatura baja para que sea fiel al dato real.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje_usuario: str`,
`nombre: str`, `nombre_usuario: str`, `personalidad: str`, `tono: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Normaliza texto antes de
algunas comparaciones o búsquedas.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `mensaje_usuario: str` - `nombre: str` -
`nombre_usuario: str` - `personalidad: str` - `tono: str`

**Funciones que usa o que están relacionadas**\
`_extraer_descripcion_visual()`, `_obtener_llm()`,
`_limpiar_respuesta_chat()`, `cargar_configuracion()`.

**Nota**\
Turno dedicado para cuando el usuario comparte una imagen. En vez de
pasar por la instrucción de personalidad completa con temperatura normal
(0.7) -- que invitaba a Gemma a divagar o inventar detalles que la
imagen no tenía -- aquí se le pide ÚNICAMENTE traducir/relatar al
español la descripción objetiva que ya generó el modelo de visión, con
temperatura baja para que sea fiel al dato real.

------------------------------------------------------------------------

### 77. `_es_consulta_ubicacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_consulta_ubicacion(texto: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `search()`, `real()`,
`compile()`, `b()`, `ndo()`, `nde()`, `nto()`, `diferencia()`, `mo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 78. `_quitar_vocativo_inicial()`

**Tipo:** Función interna

**Firma**

``` python
 def _quitar_vocativo_inicial(texto: str) -> str:
```

**Qué hace**\
Quita uno o más apodos/nombres encadenados al inicio del mensaje.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Quita uno o más apodos/nombres encadenados al inicio del mensaje.

------------------------------------------------------------------------

### 79. `liberar_vram()`

**Tipo:** Función

**Firma**

``` python
 def liberar_vram():
```

**Qué hace**\
Fuerza a Ollama a descargar los modelos de la VRAM y aborta cualquier
generación en curso.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
Un booleano en los caminos que representan éxito o fallo.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`post()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros**\
Ninguno.

**Nota**\
Fuerza a Ollama a descargar los modelos de la VRAM y aborta cualquier
generación en curso.

------------------------------------------------------------------------

### 80. `precargar_modelo_chat()`

**Tipo:** Función

**Firma**

``` python
 def precargar_modelo_chat() -> bool:
```

**Qué hace**\
Precarga el modelo calentando el PREFIJO REAL (system prompt completo +
bloque de memoria), no un mensaje de relleno desconectado. El warmup
anterior mandaba un system+human genérico que no compartía ni un token
con el prefijo real de la conversación, así que Ollama no podía
reutilizar nada: pagabas el prompt-eval DOS veces (warmup inútil +
saludo real). Ahora se arma el mismo \[system + memoria\] que usará el
saludo real de chat_tab.py, con num_predict=1 (no interesa el texto
generado, solo que Ollama procese y deje cacheado ese prefijo). Cuando
el saludo real llegue con ese mismo prefijo, reutiliza el trabajo ya
hecho y solo evalúa el mensaje humano nuevo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Aprovecha o actualiza una
caché para evitar trabajo repetido.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `_construir_instruccion_sistema()`,
`formatear_memoria_para_prompt()`, `cargar_memoria()`.

**Nota**\
Precarga el modelo calentando el PREFIJO REAL (system prompt completo +
bloque de memoria), no un mensaje de relleno desconectado. El warmup
anterior mandaba un system+human genérico que no compartía ni un token
con el prefijo real de la conversación, así que Ollama no podía
reutilizar nada: pagabas el prompt-eval DOS veces (warmup inútil +
saludo real). Ahora se arma el mismo \[system + memoria\] que usará el
saludo real de chat_tab.py, con num_predict=1 (no interesa el texto
generado, solo que Ollama procese y deje cacheado ese prefijo). Cuando
el saludo real llegue con ese mismo prefijo, reutiliza el trabajo ya
hecho y solo evalúa el mensaje humano nuevo.

------------------------------------------------------------------------

### 81. `_detectar_apertura_directa()`

**Tipo:** Función interna

**Firma**

``` python
 def _detectar_apertura_directa(mensaje: str, programas: dict):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`,
`programas: dict`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`lower()`, `_texto_contiene_palabra()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str` - `programas: dict`

**Funciones que usa o que están relacionadas**\
`_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 82. `_construir_descripcion_recordatorio()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_descripcion_recordatorio(texto_limpio: str, texto_fecha: str) -> str:
```

**Qué hace**\
Quita la fecha detectada (y el conector que a veces queda pegado justo
antes, ej. 'a la \_\_\_ que...') y cualquier palabra conectora sobrante
al inicio. Trabaja por palabras en vez de un solo regex frágil, así que
no importa si quedan espacios dobles o conectores sueltos donde estaba
la fecha.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto_limpio: str`,
`texto_fecha: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`detectada()`, `b()`, `escape()`, `sub()`, `strip()`, `split()`,
`lower()`, `pop()`, `join()`, `upper()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto_limpio: str` - `texto_fecha: str`

**Nota**\
Quita la fecha detectada (y el conector que a veces queda pegado justo
antes, ej. 'a la \_\_\_ que...') y cualquier palabra conectora sobrante
al inicio. Trabaja por palabras en vez de un solo regex frágil, así que
no importa si quedan espacios dobles o conectores sueltos donde estaba
la fecha.

------------------------------------------------------------------------

### 83. `_es_pregunta_factual()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_pregunta_factual(mensaje: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `_quitar_vocativo_inicial()`,
`lower()`, `search()`, `any()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`_quitar_vocativo_inicial()`.

------------------------------------------------------------------------

### 84. `_es_consulta_bateria()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_consulta_bateria(texto: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_texto_contiene_palabra()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 85. `_es_consulta_clima()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_consulta_clima(texto: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `_texto_contiene_palabra()`,
`Inteligente()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 86. `_gestionar_ventana_deslizante()`

**Tipo:** Función interna

**Firma**

``` python
 def _gestionar_ventana_deslizante(historial: list, max_mensajes: int = _VENTANA_DISPARO):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `historial: list`,
`max_mensajes: int = _VENTANA_DISPARO`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Aprovecha
o actualiza una caché para evitar trabajo repetido. - Normaliza texto
antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`historial()`, `any()`, `lower()`, `append()`, `clear()`, `extend()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `historial: list` -
`max_mensajes: int = _VENTANA_DISPARO`

------------------------------------------------------------------------

### 87. `_marcar_ultimo_turno()`

**Tipo:** Función interna

**Firma**

``` python
 def _marcar_ultimo_turno(es_tecnico: bool) -> None:
```

**Qué hace**\
Registra si el turno que se acaba de guardar en el historial fue técnico
(Qwen, \_historial_tecnico) o conversacional (Gemma, \_historial_chat).
SIEMPRE se llama dentro del mismo bloque `with _historial_lock:` en el
que se hizo el append correspondiente, para que quede sincronizado con
el estado real del historial.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `es_tecnico: bool`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `técnico()`, `conversacional()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `es_tecnico: bool`

**Nota**\
Registra si el turno que se acaba de guardar en el historial fue técnico
(Qwen, \_historial_tecnico) o conversacional (Gemma, \_historial_chat).
SIEMPRE se llama dentro del mismo bloque `with _historial_lock:` en el
que se hizo el append correspondiente, para que quede sincronizado con
el estado real del historial.

------------------------------------------------------------------------

### 88. `reiniciar_memoria()`

**Tipo:** Función

**Firma**

``` python
 def reiniciar_memoria() -> None:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `clear()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 89. `deshacer_ultimo_turno()`

**Tipo:** Función

**Firma**

``` python
 def deshacer_ultimo_turno() -> bool:
```

**Qué hace**\
Elimina el último par (Human, AI) del historial que se usó en el último
turno (chat o técnico), sin tocar nada más. La usa el botón 'Regenerar'
de la interfaz: primero se borra aquí el turno anterior (para no
duplicarlo en el contexto que ve el modelo) y luego chat_tab.py vuelve a
llamar a `invocar_ia` con el MISMO mensaje del usuario para pedir una
respuesta nueva. Devuelve True si había un turno completo (Human+AI)
para borrar, False si el historial ya estaba vacío o en un estado
inesperado (por ejemplo, justo después de "limpia el chat").

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `par()`, `turno()`, `anterior()`,
`completo()`, `inesperado()`, `pop()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Nota**\
Elimina el último par (Human, AI) del historial que se usó en el último
turno (chat o técnico), sin tocar nada más. La usa el botón 'Regenerar'
de la interfaz: primero se borra aquí el turno anterior (para no
duplicarlo en el contexto que ve el modelo) y luego chat_tab.py vuelve a
llamar a `invocar_ia` con el MISMO mensaje del usuario para pedir una
respuesta nueva. Devuelve True si había un turno completo (Human+AI)
para borrar, False si el historial ya estaba vacío o en un estado
inesperado (por ejemplo, justo después de "limpia el chat").

------------------------------------------------------------------------

### 90. `editar_ultimo_mensaje_ia()`

**Tipo:** Función

**Firma**

``` python
 def editar_ultimo_mensaje_ia(nuevo_texto: str) -> bool:
```

**Qué hace**\
Sobrescribe el contenido del último AIMessage guardado (en el historial
de chat o el técnico, el que se haya usado en el último turno) con el
texto que el usuario corrigió a mano en la interfaz. Así, cuando el
usuario edita en pantalla una respuesta de Zerai para arreglar un error,
el modelo también "ve" la versión corregida en los próximos turnos -- no
solo la pantalla queda bonita, el contexto real de la conversación queda
consistente con lo que el usuario aprobó. Devuelve True si se pudo
aplicar el cambio, False si el último mensaje del historial no era un
AIMessage (nada que editar) o si nuevo_texto llegó vacío.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nuevo_texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `guardado()`, `AIMessage()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nuevo_texto: str`

**Nota**\
Sobrescribe el contenido del último AIMessage guardado (en el historial
de chat o el técnico, el que se haya usado en el último turno) con el
texto que el usuario corrigió a mano en la interfaz. Así, cuando el
usuario edita en pantalla una respuesta de Zerai para arreglar un error,
el modelo también "ve" la versión corregida en los próximos turnos -- no
solo la pantalla queda bonita, el contexto real de la conversación queda
consistente con lo que el usuario aprobó. Devuelve True si se pudo
aplicar el cambio, False si el último mensaje del historial no era un
AIMessage (nada que editar) o si nuevo_texto llegó vacío.

------------------------------------------------------------------------

### 91. `_contiene_indicio_de_codigo()`

**Tipo:** Función interna

**Firma**

``` python
 def _contiene_indicio_de_codigo(mensaje: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `search()`, `count()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

------------------------------------------------------------------------

### 92. `_es_mensaje_tecnico()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_mensaje_tecnico(mensaje: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`,
`_contiene_indicio_de_codigo()`, `_texto_contiene_palabra()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`_contiene_indicio_de_codigo()`, `_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 93. `_es_comando_os()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_comando_os(mensaje: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `_texto_contiene_palabra()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 94. `_construir_instruccion_sistema()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_instruccion_sistema(nombre: str, nombre_usuario: str, personalidad: str, memoria_texto: str, es_tecnico: bool, resultado_verificacion: str = "", tono: str = "neutral") -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`,
`nombre_usuario: str`, `personalidad: str`, `memoria_texto: str`,
`es_tecnico: bool`, `resultado_verificacion: str = ""`,
`tono: str = "neutral"`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `return()`, `fijo()`, `GEMMA()`,
`cargar_configuracion()`, `get()`, `lower()`,
`obtener_ubicacion_actual()`, `append()`, `REAL()`, `ciudad()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre: str` - `nombre_usuario: str` -
`personalidad: str` - `memoria_texto: str` - `es_tecnico: bool` -
`resultado_verificacion: str = ""` - `tono: str = "neutral"`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `obtener_ubicacion_actual()`.

------------------------------------------------------------------------

### 95. `_texto_contiene_palabra()`

**Tipo:** Función interna

**Firma**

``` python
 def _texto_contiene_palabra(texto: str, palabras) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`, `palabras`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `search()`, `escape()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `palabras`

------------------------------------------------------------------------

### 96. `_quitar_frases_de_soporte()`

**Tipo:** Función interna

**Firma**

``` python
 def _quitar_frases_de_soporte(texto: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`split()`, `strip()`, `search()`, `append()`, `join()`, `compile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 97. `_respuestas_son_similares()`

**Tipo:** Función interna

**Firma**

``` python
 def _respuestas_son_similares(actual: str, anterior: str, umbral: float = 0.65) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `actual: str`,
`anterior: str`, `umbral: float = 0.65`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`sub()`, `strip()`, `lower()`, `SequenceMatcher()`, `ratio()`,
`split()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `actual: str` - `anterior: str` -
`umbral: float = 0.65`

------------------------------------------------------------------------

### 98. `_limpiar_basura_generada()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_basura_generada(texto: str, nombre_ia: str, nombre_usuario: str, tono: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`nombre_ia: str`, `nombre_usuario: str`, `tono: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`cargar_configuracion()`, `get()`, `strip()`, `lower()`, `sub()`,
`escape()`, `replace()`, `find()`, `endswith()`, `count()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `nombre_ia: str` -
`nombre_usuario: str` - `tono: str`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`.

------------------------------------------------------------------------

### 99. `_es_peticion_de_receta()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_peticion_de_receta(texto: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_texto_contiene_palabra()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 100. `_construir_query_receta()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_query_receta(texto_lower: str) -> str:
```

**Qué hace**\
Limpia el mensaje completo para armar una consulta de búsqueda tipo
'receta de brownie', quitando verbos de petición y muletillas.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto_lower: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`sub()`, `escape()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto_lower: str`

**Nota**\
Limpia el mensaje completo para armar una consulta de búsqueda tipo
'receta de brownie', quitando verbos de petición y muletillas.

------------------------------------------------------------------------

### 101. `_quiere_respuesta_larga()`

**Tipo:** Función interna

**Firma**

``` python
 def _quiere_respuesta_larga(mensaje_usuario: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje_usuario: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `_es_peticion_de_receta()`,
`_texto_contiene_palabra()`, `compile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje_usuario: str`

**Funciones que usa o que están relacionadas**\
`_es_peticion_de_receta()`, `_texto_contiene_palabra()`.

------------------------------------------------------------------------

### 102. `_forzar_brevedad()`

**Tipo:** Función interna

**Firma**

``` python
 def _forzar_brevedad(texto: str, maximo_oraciones: int = 2, maximo_caracteres: int = 350) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`maximo_oraciones: int = 2`, `maximo_caracteres: int = 350`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `split()`, `strip()`, `join()`,
`findall()`, `rsplit()`, `rstrip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `maximo_oraciones: int = 2` -
`maximo_caracteres: int = 350`

------------------------------------------------------------------------

### 103. `_limpiar_respuesta_chat()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_respuesta_chat(texto: str, nombre_ia: str, nombre_usuario: str, tono: str, mensaje_usuario: str = "", es_chiste: bool = False) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`nombre_ia: str`, `nombre_usuario: str`, `tono: str`,
`mensaje_usuario: str = ""`, `es_chiste: bool = False`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_quitar_frases_de_soporte()`,
`_limpiar_basura_generada()`, `_quiere_respuesta_larga()`,
`_forzar_brevedad()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `nombre_ia: str` -
`nombre_usuario: str` - `tono: str` - `mensaje_usuario: str = ""` -
`es_chiste: bool = False`

**Funciones que usa o que están relacionadas**\
`_quitar_frases_de_soporte()`, `_limpiar_basura_generada()`,
`_quiere_respuesta_larga()`, `_forzar_brevedad()`.

------------------------------------------------------------------------

### 104. `_obtener_llm()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_llm(modelo: str, temperatura: float, tiempo_memoria: str = KEEP_ALIVE, penalizacion_repeticion: float = 1.0, max_tokens: int | None = None, num_ctx: int = 4096, permitir_parrafos: bool = False) -> ChatOllama:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `modelo: str`,
`temperatura: float`, `tiempo_memoria: str = KEEP_ALIVE`,
`penalizacion_repeticion: float = 1.0`, `max_tokens: int | None = None`,
`num_ctx: int = 4096`, `permitir_parrafos: bool = False`.

**Qué devuelve**\
`ChatOllama`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `get()`, `caché()`, `ChatOllama()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `modelo: str` - `temperatura: float` -
`tiempo_memoria: str = KEEP_ALIVE` -
`penalizacion_repeticion: float = 1.0` -
`max_tokens: int | None = None` - `num_ctx: int = 4096` -
`permitir_parrafos: bool = False`

------------------------------------------------------------------------

### 105. `_construir_instruccion_documento()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_instruccion_documento(nombre: str, nombre_usuario: str, tono: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`,
`nombre_usuario: str`, `tono: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `return()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre: str` - `nombre_usuario: str` - `tono: str`

------------------------------------------------------------------------

### 106. `generar_reaccion_autonoma()`

**Tipo:** Función

**Firma**

``` python
 def generar_reaccion_autonoma(evento_sistema: str) -> str:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `evento_sistema: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `evento_sistema: str`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `_obtener_llm()`,
`_construir_instruccion_sistema()`, `_quitar_frases_de_soporte()`,
`_limpiar_respuesta_chat()`.

------------------------------------------------------------------------

### 107. `_obtener_prefill_memoria()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_prefill_memoria(mensaje: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en `lower()`,
`cargar_memoria()`, `search()`, `b()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`cargar_memoria()`.

------------------------------------------------------------------------

### 108. `_en_cooldown()`

**Tipo:** Función interna

**Firma**

``` python
 def _en_cooldown(clave: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `clave: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Usa
bloques `with` para gestionar recursos de forma controlada. - Protege
parte del estado compartido frente a accesos simultáneos. - Apoya su
trabajo en `monotonic()`, `get()`, `and()`, `items()`, `startswith()`,
`split()`, `categoría()`, `join()`, `keys()`, `mascota()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `clave: str`

------------------------------------------------------------------------

### 109. `invocar_ia()`

**Tipo:** Función

**Firma**

``` python
def invocar_ia(mensaje_usuario: str, texto_adjunto: str = "", modo_codigo: bool = False) -> str:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje_usuario: str`,
`texto_adjunto: str = ""`, `modo_codigo: bool = False`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `mensaje_usuario: str` - `texto_adjunto: str = ""` -
`modo_codigo: bool = False`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `_quitar_etiqueta_voz()`,
`_responder_descripcion_imagen()`, `_marcar_ultimo_turno()`,
`_gestionar_ventana_deslizante()`.

------------------------------------------------------------------------

## 9. Monitor del sistema y chistes

**Ruta:** `services/system_monitor.py + servicios relacionados`\
**Funciones/métodos:** 13

**Dependencias que usa este módulo:** `threading`, `time`, `psutil`,
`model.config_manager`, `model.task_manager`, `services.ai_agent`,
`difflib`, `json`, `os`, `random`, `re`, `requests`, `bs4`,
`utils.paths_utils`.

### 110. `__init__()`

**Tipo:** Método interno · **Clase:** `SystemMonitor`

**Firma**

``` python
def __init__(self, callback_gui):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `callback_gui`

**Funciones que usa o que están relacionadas**\
`start()`.

------------------------------------------------------------------------

### 111. `_loop()`

**Tipo:** Función interna

**Firma**

``` python
 def _loop(self):
```

**Qué hace**\
" chistes_manager.py -------------------- Obtiene un chiste (general o
por tema), primero online y luego offline, con rotación por uso. Incluye
la Opción Nuclear para aniquilar títulos SEO y filtros contra fragmentos
huérfanos.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Protege parte del estado compartido frente a
accesos simultáneos. - Apoya su trabajo en `cargar_configuracion()`,
`sensors_battery()`, `get()`, `callback_gui()`,
`generar_reaccion_autonoma()`, `natural()`, `obtener_tareas_vencidas()`,
`marcar_notificada()`, `sleep()`, `chiste()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`, `generar_reaccion_autonoma()`,
`obtener_tareas_vencidas()`, `marcar_notificada()`.

**Nota**\
" chistes_manager.py -------------------- Obtiene un chiste (general o
por tema), primero online y luego offline, con rotación por uso. Incluye
la Opción Nuclear para aniquilar títulos SEO y filtros contra fragmentos
huérfanos.

------------------------------------------------------------------------

### 112. `_cargar_chistes()`

**Tipo:** Función interna

**Firma**

``` python
 def _cargar_chistes() -> list:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Apoya su trabajo en
`exists()`, `load()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`, `registro por consola`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 113. `_guardar_chistes()`

**Tipo:** Función interna

**Firma**

``` python
 def _guardar_chistes(chistes: list) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `chistes: list`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Usa bloques `with`
para gestionar recursos de forma controlada. - Apoya su trabajo en
`makedirs()`, `dirname()`, `dump()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`, `registro por consola`.

**Parámetros** - `chistes: list`

------------------------------------------------------------------------

### 114. `_buscar_existente()`

**Tipo:** Función interna

**Firma**

``` python
 def _buscar_existente(chistes: list, texto: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `chistes: list`,
`texto: str`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`strip()`, `lower()`, `get()`, `SequenceMatcher()`, `ratio()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `chistes: list` - `texto: str`

------------------------------------------------------------------------

### 115. `_elegir_offline()`

**Tipo:** Función interna

**Firma**

``` python
 def _elegir_offline(chistes: list):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `chistes: list`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `choice()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `chistes: list`

------------------------------------------------------------------------

### 116. `_chiste_esta_completo()`

**Tipo:** Función interna

**Firma**

``` python
 def _chiste_esta_completo(texto: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `endswith()`, `split()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 117. `_parece_chiste()`

**Tipo:** Función interna

**Firma**

``` python
 def _parece_chiste(texto: str, estricto: bool = False) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`estricto: bool = False`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `any()`, `b()`, `join()`,
`search()`, `match()`, `strip()`, `findall()`, `count()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `estricto: bool = False`

------------------------------------------------------------------------

### 118. `_limpiar_chiste_extraido()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_chiste_extraido(texto: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 119. `_scrape_y_extraer_chistes()`

**Tipo:** Función interna

**Firma**

``` python
 def _scrape_y_extraer_chistes(url: str) -> list:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `url: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `BeautifulSoup()`, `soup()`,
`extract()`, `find_all()`, `get_text()`, `sub()`, `strip()`,
`_parece_chiste()`, `_chiste_esta_completo()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros** - `url: str`

**Funciones que usa o que están relacionadas**\
`_parece_chiste()`, `_chiste_esta_completo()`.

------------------------------------------------------------------------

### 120. `_buscar_chiste_online()`

**Tipo:** Función interna

**Firma**

``` python
 def _buscar_chiste_online(chistes_guardados: list = None, tema: str = "") -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`chistes_guardados: list = None`, `tema: str = ""`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `_recolectar_candidatos_ddg()`,
`type()`, `shuffle()`, `_scrape_y_extraer_chistes()`,
`_buscar_existente()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `chistes_guardados: list = None` - `tema: str = ""`

**Funciones que usa o que están relacionadas**\
`_recolectar_candidatos_ddg()`, `_scrape_y_extraer_chistes()`,
`_buscar_existente()`.

------------------------------------------------------------------------

### 121. `borrar_ultimo_chiste()`

**Tipo:** Función

**Firma**

``` python
 def borrar_ultimo_chiste() -> bool:
```

**Qué hace**\
Borra el último chiste contado del archivo JSON.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `_cargar_chistes()`, `get()`,
`_guardar_chistes()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_cargar_chistes()`, `_guardar_chistes()`.

**Nota**\
Borra el último chiste contado del archivo JSON.

------------------------------------------------------------------------

### 122. `obtener_chiste()`

**Tipo:** Función

**Firma**

``` python
 def obtener_chiste(tema: str = "") -> str:
```

**Qué hace**\
Obtiene un dato o estado calculado por el módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `tema: str = ""`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `_cargar_chistes()`,
`verificar_conexion()`, `_buscar_chiste_online()`, `append()`,
`_guardar_chistes()`, `get()`, `lower()`, `_elegir_offline()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `tema: str = ""`

**Funciones que usa o que están relacionadas**\
`_cargar_chistes()`, `verificar_conexion()`, `_buscar_chiste_online()`,
`_guardar_chistes()`, `_elegir_offline()`.

------------------------------------------------------------------------

## 10. Identidad, indexación y búsqueda de archivos

**Ruta:** `services/file_indexer.py + servicios relacionados`\
**Funciones/métodos:** 55

**Dependencias que usa este módulo:** `re`, `model.config_manager`,
`os`, `json`, `time`, `pickle`, `requests`, `datetime`,
`concurrent.futures`, `difflib`.

### 123. `inyectar_identidad_oculta()`

**Tipo:** Función

**Firma**

``` python
 def inyectar_identidad_oculta(mensaje_original: str) -> str:
```

**Qué hace**\
Evalúa si la pregunta es autoreferencial/afectiva usando filtros
inteligentes. Evita falsos positivos en preguntas enciclopédicas
(factuales).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje_original: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `enciclopédicas()`, `search()`,
`ignorar()`, `Gramatical()`, `cargar_configuracion()`, `get()`,
`strip()`, `ultrarrápido()`, `lista()`, `IMPORTANTE()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `mensaje_original: str`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`.

**Nota**\
Evalúa si la pregunta es autoreferencial/afectiva usando filtros
inteligentes. Evita falsos positivos en preguntas enciclopédicas
(factuales).

------------------------------------------------------------------------

### 124. `calcular_estructura_carpetas()`

**Tipo:** Función

**Firma**

``` python
 def calcular_estructura_carpetas(indice: list[dict], raiz: str) -> tuple[dict, dict, dict]:
```

**Qué hace**\
A partir del índice plano ya escaneado (sin tocar el disco de nuevo),
reconstruye en memoria: - pesos: {carpeta: {"tamano_bytes",
"num_archivos"}} TOTAL acumulado (recursivo) de esa carpeta y todo lo
que contiene. - archivos_directos: {carpeta: \[archivos que están
DIRECTAMENTE ahí\]} - subcarpetas: {carpeta: {subcarpetas directas que
sí tienen algún archivo dentro, en cualquier nivel}} Nota: carpetas
totalmente vacías no aparecen -- el índice es de archivos, no de
carpetas; es la misma limitación de cualquier índice construido así, sin
un recorrido de directorios aparte.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`raiz: str`.

**Qué devuelve**\
`tuple[dict, dict, dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `escaneado()`, `acumulado()`, `normpath()`, `dirname()`,
`setdefault()`, `append()`, `add()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `raiz: str`

**Nota**\
A partir del índice plano ya escaneado (sin tocar el disco de nuevo),
reconstruye en memoria: - pesos: {carpeta: {"tamano_bytes",
"num_archivos"}} TOTAL acumulado (recursivo) de esa carpeta y todo lo
que contiene. - archivos_directos: {carpeta: \[archivos que están
DIRECTAMENTE ahí\]} - subcarpetas: {carpeta: {subcarpetas directas que
sí tienen algún archivo dentro, en cualquier nivel}} Nota: carpetas
totalmente vacías no aparecen -- el índice es de archivos, no de
carpetas; es la misma limitación de cualquier índice construido así, sin
un recorrido de directorios aparte.

------------------------------------------------------------------------

### 125. `formatear_tamano()`

**Tipo:** Función

**Firma**

``` python
 def formatear_tamano(tamano_bytes: int) -> str:
```

**Qué hace**\
Convierte datos internos a un formato listo para mostrar o consumir.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `tamano_bytes: int`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `tamano_bytes: int`

------------------------------------------------------------------------

### 126. `_es_reparse_point()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_reparse_point(entrada: os.DirEntry) -> bool:
```

**Qué hace**\
Detecta junctions/symlinks de Windows (ej. las carpetas de
compatibilidad dentro del perfil de usuario que apuntan de vuelta a otra
carpeta). Sin este filtro, cada una se vuelve a escanear como si fuera
una carpeta normal -- causa más probable de la lentitud.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `entrada: os.DirEntry`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`Windows()`, `stat()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `entrada: os.DirEntry`

**Nota**\
Detecta junctions/symlinks de Windows (ej. las carpetas de
compatibilidad dentro del perfil de usuario que apuntan de vuelta a otra
carpeta). Sin este filtro, cada una se vuelve a escanear como si fuera
una carpeta normal -- causa más probable de la lentitud.

------------------------------------------------------------------------

### 127. `_archivos_directos()`

**Tipo:** Función interna

**Firma**

``` python
 def _archivos_directos(carpeta: str) -> list:
```

**Qué hace**\
Solo los archivos DENTRO de 'carpeta', sin bajar a subcarpetas.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `carpeta: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Normaliza texto antes de algunas comparaciones o
búsquedas.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `carpeta: str`

**Nota**\
Solo los archivos DENTRO de 'carpeta', sin bajar a subcarpetas.

------------------------------------------------------------------------

### 128. `_escanear_carpeta()`

**Tipo:** Función interna

**Firma**

``` python
 def _escanear_carpeta(carpeta: str) -> list:
```

**Qué hace**\
Escaneo recursivo de UNA carpeta raíz. Separado de reindexar() para
poder correr varias instancias en paralelo, una por hilo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `carpeta: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Normaliza texto antes de algunas comparaciones o
búsquedas.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `carpeta: str`

**Funciones que usa o que están relacionadas**\
`reindexar()`, `_archivos_directos()`, `_es_reparse_point()`.

**Nota**\
Escaneo recursivo de UNA carpeta raíz. Separado de reindexar() para
poder correr varias instancias en paralelo, una por hilo.

------------------------------------------------------------------------

### 129. `__init__()`

**Tipo:** Función interna

**Firma**

``` python
 def __init__(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Ejecuta la lógica propia de la operación y entrega
el resultado al código que la llamó.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 130. `reindexar()`

**Tipo:** Función

**Firma**

``` python
 def reindexar(self, rutas: list[str]) -> dict:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `rutas: list[str]`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Aprovecha o actualiza una caché para evitar trabajo
repetido.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `rutas: list[str]`

**Funciones que usa o que están relacionadas**\
`_es_reparse_point()`.

------------------------------------------------------------------------

### 131. `_guardar_cache()`

**Tipo:** Función interna

**Firma**

``` python
 def _guardar_cache(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Usa bloques `with`
para gestionar recursos de forma controlada. - Aprovecha o actualiza una
caché para evitar trabajo repetido. - Apoya su trabajo en `makedirs()`,
`dirname()`, `dump()`.

**Qué modifica o toca**\
`archivos/carpetas`, `registro por consola`.

**Parámetros**

------------------------------------------------------------------------

### 132. `cargar_cache()`

**Tipo:** Función

**Firma**

``` python
 def cargar_cache(self) -> bool:
```

**Qué hace**\
Carga el índice guardado en disco (instantáneo) en vez de reescanear.
Devuelve False si no había caché.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Aprovecha o actualiza una
caché para evitar trabajo repetido. - Apoya su trabajo en `disco()`,
`exists()`, `load()`, `get()`, `FILTROS()`.

**Qué modifica o toca**\
`archivos/carpetas`, `registro por consola`.

**Parámetros**

**Nota**\
Carga el índice guardado en disco (instantáneo) en vez de reescanear.
Devuelve False si no había caché.

------------------------------------------------------------------------

### 133. `buscar_por_nombre()`

**Tipo:** Función

**Firma**

``` python
 def buscar_por_nombre(indice: list[dict], texto: str) -> list[dict]:
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`texto: str`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `_normalizar()`, `sub()`, `lower()`,
`strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `texto: str`

**Funciones que usa o que están relacionadas**\
`_normalizar()`.

------------------------------------------------------------------------

### 134. `_normalizar()`

**Tipo:** Método interno · **Clase:** `FileIndexer`

**Firma**

``` python
def _normalizar(s: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `s: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `lower()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `s: str`

------------------------------------------------------------------------

### 135. `buscar_por_extension()`

**Tipo:** Función

**Firma**

``` python
 def buscar_por_extension(indice: list[dict], extensiones: list[str]) -> list[dict]:
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`extensiones: list[str]`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `lstrip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `extensiones: list[str]`

------------------------------------------------------------------------

### 136. `buscar_fotos()`

**Tipo:** Función

**Firma**

``` python
 def buscar_fotos(indice: list[dict], fecha_desde: float = None, fecha_hasta: float = None) -> list[dict]:
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`fecha_desde: float = None`, `fecha_hasta: float = None`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_filtrar_por_fecha()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `fecha_desde: float = None` -
`fecha_hasta: float = None`

**Funciones que usa o que están relacionadas**\
`_filtrar_por_fecha()`.

------------------------------------------------------------------------

### 137. `buscar_por_tamano()`

**Tipo:** Función

**Firma**

``` python
 def buscar_por_tamano(indice: list[dict], min_mb: float = None, max_mb: float = None) -> list[dict]:
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`min_mb: float = None`, `max_mb: float = None`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `min_mb: float = None` -
`max_mb: float = None`

------------------------------------------------------------------------

### 138. `buscar_por_fecha()`

**Tipo:** Función

**Firma**

``` python
 def buscar_por_fecha(indice: list[dict], fecha_desde: float = None, fecha_hasta: float = None) -> list[dict]:
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`fecha_desde: float = None`, `fecha_hasta: float = None`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Apoya su trabajo en `_filtrar_por_fecha()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `fecha_desde: float = None` -
`fecha_hasta: float = None`

**Funciones que usa o que están relacionadas**\
`_filtrar_por_fecha()`.

------------------------------------------------------------------------

### 139. `_filtrar_por_fecha()`

**Tipo:** Función interna

**Firma**

``` python
 def _filtrar_por_fecha(indice: list[dict], fecha_desde: float, fecha_hasta: float) -> list[dict]:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`fecha_desde: float`, `fecha_hasta: float`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `NOMBRE()`, `recursos()`,
`frozenset()`, `compile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `fecha_desde: float` -
`fecha_hasta: float`

------------------------------------------------------------------------

### 140. `_normalizar_para_idioma()`

**Tipo:** Función interna

**Firma**

``` python
 def _normalizar_para_idioma(nombre_archivo: str) -> list[str]:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_archivo: str`.

**Qué devuelve**\
`list[str]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `splitext()`, `sub()`, `camelCase()`,
`lower()`, `findall()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_archivo: str`

------------------------------------------------------------------------

### 141. `detectar_idioma_nombre()`

**Tipo:** Función

**Firma**

``` python
 def detectar_idioma_nombre(nombre_archivo: str) -> str:
```

**Qué hace**\
Heurística ligera y 100% local para adivinar si el NOMBRE de un archivo
está en español o en inglés, sin usar el LLM. Se basa en listas de
palabras frecuentes + presencia de tildes/ñ/¿/¡ como señal fuerte de
español. Devuelve 'es', 'en' o '' si no se puede determinar con
confianza (nombres como fechas, códigos, IMG_1234, etc. -- en ese caso
NO se arriesga una etiqueta, se excluye del filtro de idioma).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_archivo: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `confianza()`,
`_normalizar_para_idioma()`, `search()`, `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_archivo: str`

**Funciones que usa o que están relacionadas**\
`_normalizar_para_idioma()`.

**Nota**\
Heurística ligera y 100% local para adivinar si el NOMBRE de un archivo
está en español o en inglés, sin usar el LLM. Se basa en listas de
palabras frecuentes + presencia de tildes/ñ/¿/¡ como señal fuerte de
español. Devuelve 'es', 'en' o '' si no se puede determinar con
confianza (nombres como fechas, códigos, IMG_1234, etc. -- en ese caso
NO se arriesga una etiqueta, se excluye del filtro de idioma).

------------------------------------------------------------------------

### 142. `buscar_por_idioma()`

**Tipo:** Función

**Firma**

``` python
 def buscar_por_idioma(indice: list[dict], idioma: str) -> list[dict]:
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`idioma: str`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `strip()`, `in()`,
`detectar_idioma_nombre()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `idioma: str`

**Funciones que usa o que están relacionadas**\
`detectar_idioma_nombre()`.

------------------------------------------------------------------------

### 143. `_detectar_idioma_solicitado()`

**Tipo:** Función interna

**Firma**

``` python
 def _detectar_idioma_solicitado(texto: str) -> str | None:
```

**Qué hace**\
Detecta si la CONSULTA del usuario pide un idioma concreto (ej. 'que
estén en español', 'con nombre en inglés').

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `concreto()`, `search()`, `compile()`,
`bcaptura()`, `bpantallazo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Detecta si la CONSULTA del usuario pide un idioma concreto (ej. 'que
estén en español', 'con nombre en inglés').

------------------------------------------------------------------------

### 144. `_es_consulta_captura_pantalla()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_consulta_captura_pantalla(texto: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `search()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 145. `buscar_capturas_pantalla()`

**Tipo:** Función

**Firma**

``` python
 def buscar_capturas_pantalla(indice: list[dict]) -> list[dict]:
```

**Qué hace**\
Las capturas de pantalla no tienen extensión propia (son png/jpg
normales, indistinguibles de una foto por extensión) -- se identifican
por patrón de nombre según la convención del SO que las genera (Windows:
'Screenshot (N)'/'Captura de pantalla (N)'; macOS: 'Screenshot
2024-01-15 at...'; Android: 'Screenshot_20240115...').

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `propia()`, `genera()`, `Screenshot()`,
`pantalla()`, `compile()`, `search()`, `frozenset()`, `ARCHIVO()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]`

**Nota**\
Las capturas de pantalla no tienen extensión propia (son png/jpg
normales, indistinguibles de una foto por extensión) -- se identifican
por patrón de nombre según la convención del SO que las genera (Windows:
'Screenshot (N)'/'Captura de pantalla (N)'; macOS: 'Screenshot
2024-01-15 at...'; Android: 'Screenshot_20240115...').

------------------------------------------------------------------------

### 146. `_detectar_extensiones()`

**Tipo:** Función interna

**Firma**

``` python
 def _detectar_extensiones(texto: str):
```

**Qué hace**\
Reconoce categorías comunes ('fotos', 'documentos', 'videos', 'música',
'comprimidos', 'ejecutables') o una extensión suelta mencionada
explícitamente (ej. 'pdf', 'png', 'exe'). Devuelve (lista_extensiones,
etiqueta) o None si no encontró nada.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `comunes()`, `explícitamente()`,
`Devuelve()`, `search()`, `b()`, `group()`, `RELATIVAS()`,
`interpretar_consulta_tamano()`, `arbitrario()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`interpretar_consulta_tamano()`.

**Nota**\
Reconoce categorías comunes ('fotos', 'documentos', 'videos', 'música',
'comprimidos', 'ejecutables') o una extensión suelta mencionada
explícitamente (ej. 'pdf', 'png', 'exe'). Devuelve (lista_extensiones,
etiqueta) o None si no encontró nada.

------------------------------------------------------------------------

### 147. `_ultimo_dia_del_mes()`

**Tipo:** Función interna

**Firma**

``` python
 def _ultimo_dia_del_mes(anio: int, mes: int) -> datetime:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `anio: int`, `mes: int`.

**Qué devuelve**\
`datetime`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `datetime()`, `timedelta()`,
`palabras()`, `dígito()`, `join()`, `keys()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `anio: int` - `mes: int`

------------------------------------------------------------------------

### 148. `_numero_fecha_a_int()`

**Tipo:** Función interna

**Firma**

``` python
 def _numero_fecha_a_int(numero_str: str) -> int:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `numero_str: str`.

**Qué devuelve**\
`int`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `isdigit()`, `get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `numero_str: str`

------------------------------------------------------------------------

### 149. `_delta_por_unidad()`

**Tipo:** Función interna

**Firma**

``` python
 def _delta_por_unidad(cantidad: int, unidad: str) -> timedelta:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `cantidad: int`,
`unidad: str`.

**Qué devuelve**\
`timedelta`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `startswith()`, `timedelta()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `cantidad: int` - `unidad: str`

------------------------------------------------------------------------

### 150. `interpretar_consulta_fecha()`

**Tipo:** Función

**Firma**

``` python
 def interpretar_consulta_fecha(consulta: str) -> dict | None:
```

**Qué hace**\
Resuelve frases de fecha relativa/explícita comunes en español ('este
año', 'el mes pasado', 'últimos 30 días', 'en marzo', 'hoy', 'ayer'...)
con aritmética exacta de calendario, en vez de pedirle al LLM que
calcule fechas. Devuelve {"fecha_desde", "fecha_hasta"} (strings
'YYYY-MM-DD', cualquiera puede ser None) o None si el texto no menciona
ninguna fecha reconocible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`dict | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `español()`, `lower()`, `now()`,
`search()`, `strftime()`, `timedelta()`, `mes()`, `group()`,
`startswith()`, `weekday()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str`

**Nota**\
Resuelve frases de fecha relativa/explícita comunes en español ('este
año', 'el mes pasado', 'últimos 30 días', 'en marzo', 'hoy', 'ayer'...)
con aritmética exacta de calendario, en vez de pedirle al LLM que
calcule fechas. Devuelve {"fecha_desde", "fecha_hasta"} (strings
'YYYY-MM-DD', cualquiera puede ser None) o None si el texto no menciona
ninguna fecha reconocible.

------------------------------------------------------------------------

### 151. `_numero_a_mb()`

**Tipo:** Función interna

**Firma**

``` python
 def _numero_a_mb(numero_str: str, unidad: str) -> float:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `numero_str: str`,
`unidad: str`.

**Qué devuelve**\
`float`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `strip()`, `lower()`, `get()`,
`replace()`, `startswith()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `numero_str: str` - `unidad: str`

------------------------------------------------------------------------

### 152. `interpretar_consulta_top_pesados()`

**Tipo:** Función

**Firma**

``` python
 def interpretar_consulta_top_pesados(consulta: str) -> dict | None:
```

**Qué hace**\
Detecta pedidos de 'los archivos más pesados/grandes' -- esto es un
ORDEN, no un filtro con umbral, así que no necesita (ni debe) pasar por
el LLM. Devuelve None si no aplica.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`dict | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `necesita()`, `lower()`, `search()`,
`group()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str`

**Nota**\
Detecta pedidos de 'los archivos más pesados/grandes' -- esto es un
ORDEN, no un filtro con umbral, así que no necesita (ni debe) pasar por
el LLM. Devuelve None si no aplica.

------------------------------------------------------------------------

### 153. `interpretar_consulta_tamano()`

**Tipo:** Función

**Firma**

``` python
 def interpretar_consulta_tamano(consulta: str) -> dict | None:
```

**Qué hace**\
Resuelve patrones de tamaño ('más de N GB/MB', 'N GB o más', 'al menos N
MB', 'no más de N GB', fracciones en palabras como 'medio giga', y
aproximaciones como 'pesen como medio giga') con regex + aritmética
exacta en Python, en vez de pedirle al LLM que haga esta conversión a
mano. Un modelo de 3B cuantizado falla justo este tipo de
aritmética/conversión implícita -- confirmado en producción con fallos
consistentes en consultas tan simples como "medio giga". Devuelve None
si el texto no calza con ningún patrón conocido, para que el llamador
haga fallback (palabras clave, y luego LLM).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`dict | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `tamaño()`, `fallback()`, `lower()`,
`search()`, `groups()`, `_numero_a_mb()`, `startswith()`, `substring()`,
`aproximaciones()`, `compile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str`

**Funciones que usa o que están relacionadas**\
`_numero_a_mb()`.

**Nota**\
Resuelve patrones de tamaño ('más de N GB/MB', 'N GB o más', 'al menos N
MB', 'no más de N GB', fracciones en palabras como 'medio giga', y
aproximaciones como 'pesen como medio giga') con regex + aritmética
exacta en Python, en vez de pedirle al LLM que haga esta conversión a
mano. Un modelo de 3B cuantizado falla justo este tipo de
aritmética/conversión implícita -- confirmado en producción con fallos
consistentes en consultas tan simples como "medio giga". Devuelve None
si el texto no calza con ningún patrón conocido, para que el llamador
haga fallback (palabras clave, y luego LLM).

------------------------------------------------------------------------

### 154. `_detectar_texto_nombre()`

**Tipo:** Función interna

**Firma**

``` python
 def _detectar_texto_nombre(consulta: str) -> str | None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`str | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `search()`, `group()`, `strip()`,
`lower()`, `NATURAL()`, `interpretar_consulta_combinada()`, `casos()`,
`criterios()`, `null()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str`

**Funciones que usa o que están relacionadas**\
`interpretar_consulta_combinada()`.

------------------------------------------------------------------------

### 155. `interpretar_consulta_ia()`

**Tipo:** Función

**Firma**

``` python
 def interpretar_consulta_ia(consulta: str, modelo: str = MODELO_CHAT_DEFAULT) -> dict:
```

**Qué hace**\
Le pide al modelo elegido (chat o código, para que pruebes cuál entiende
mejor este tipo de instrucción) que convierta la consulta en un filtro
estructurado. Devuelve {} si algo falla. NOTA: esta función (vía LLM) es
el ÚLTIMO RECURSO. interpretar_consulta() prueba primero varios parsers
determinísticos (tamaño, fecha, tipo de archivo, idioma, top-pesados,
texto entre comillas) que no fallan aritmética/calendario ni necesitan
tocar el modelo -- mucho más rápido y fiable en hardware de bajos
recursos. Solo se llega aquí si ninguno de ellos reconoció nada en la
consulta.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`,
`modelo: str = MODELO_CHAT_DEFAULT`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en `elegido()`,
`función()`, `interpretar_consulta()`, `determinísticos()`, `format()`,
`now()`, `strftime()`, `post()`, `get()`, `strip()`.

**Qué modifica o toca**\
`JSON`, `red o recursos externos`, `registro por consola`.

**Parámetros** - `consulta: str` - `modelo: str = MODELO_CHAT_DEFAULT`

**Funciones que usa o que están relacionadas**\
`interpretar_consulta()`.

**Nota**\
Le pide al modelo elegido (chat o código, para que pruebes cuál entiende
mejor este tipo de instrucción) que convierta la consulta en un filtro
estructurado. Devuelve {} si algo falla. NOTA: esta función (vía LLM) es
el ÚLTIMO RECURSO. interpretar_consulta() prueba primero varios parsers
determinísticos (tamaño, fecha, tipo de archivo, idioma, top-pesados,
texto entre comillas) que no fallan aritmética/calendario ni necesitan
tocar el modelo -- mucho más rápido y fiable en hardware de bajos
recursos. Solo se llega aquí si ninguno de ellos reconoció nada en la
consulta.

------------------------------------------------------------------------

### 156. `interpretar_consulta_combinada()`

**Tipo:** Función

**Firma**

``` python
 def interpretar_consulta_combinada(consulta: str, modelo: str = MODELO_CODIGO_DEFAULT) -> dict:
```

**Qué hace**\
Punto de entrada real usado por la UI. Acumula TODOS los criterios
deterministas que reconozca (tipo de archivo, capturas de pantalla,
tamaño, fecha, idioma, texto en el nombre, orden) y los devuelve juntos
en un filtro que ejecutar_filtro() aplica como AND. Si NADA determinista
calza, antes de tocar el LLM se intenta un match por palabras clave
contra el nombre real de archivo (determinista, cero alucinación). El
LLM queda como ÚLTIMO recurso real, solo si ni los parsers ni las
palabras clave dieron nada -- en producción, dejarlo como primer
fallback resultó en fallos consistentes (inventaba fechas de "hoy" sin
que el usuario las pidiera, texto que no calzaba con nombres reales de
archivo, etc.).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`,
`modelo: str = MODELO_CODIGO_DEFAULT`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `reconozca()`, `ejecutar_filtro()`,
`archivo()`, `consistentes()`, `lower()`,
`_es_consulta_captura_pantalla()`, `append()`,
`_detectar_extensiones()`, `interpretar_consulta_tamano()`,
`interpretar_consulta_top_pesados()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `consulta: str` - `modelo: str = MODELO_CODIGO_DEFAULT`

**Funciones que usa o que están relacionadas**\
`ejecutar_filtro()`, `_es_consulta_captura_pantalla()`,
`_detectar_extensiones()`, `interpretar_consulta_tamano()`,
`interpretar_consulta_top_pesados()`.

**Nota**\
Punto de entrada real usado por la UI. Acumula TODOS los criterios
deterministas que reconozca (tipo de archivo, capturas de pantalla,
tamaño, fecha, idioma, texto en el nombre, orden) y los devuelve juntos
en un filtro que ejecutar_filtro() aplica como AND. Si NADA determinista
calza, antes de tocar el LLM se intenta un match por palabras clave
contra el nombre real de archivo (determinista, cero alucinación). El
LLM queda como ÚLTIMO recurso real, solo si ni los parsers ni las
palabras clave dieron nada -- en producción, dejarlo como primer
fallback resultó en fallos consistentes (inventaba fechas de "hoy" sin
que el usuario las pidiera, texto que no calzaba con nombres reales de
archivo, etc.).

------------------------------------------------------------------------

### 157. `interpretar_consulta()`

**Tipo:** Función

**Firma**

``` python
 def interpretar_consulta(consulta: str, modelo: str = MODELO_CHAT_DEFAULT) -> dict:
```

**Qué hace**\
Punto de entrada recomendado para la UI (nombre mantenido por
compatibilidad con el resto de la app). Delega en
interpretar_consulta_combinada(), que ahora soporta cualquier
combinación de criterios (tipo de archivo, tamaño, fecha, idioma, texto
en el nombre, orden) resueltos sin LLM cuando es posible.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`,
`modelo: str = MODELO_CHAT_DEFAULT`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Apoya su trabajo en `UI()`,
`interpretar_consulta_combinada()`, `criterios()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str` - `modelo: str = MODELO_CHAT_DEFAULT`

**Funciones que usa o que están relacionadas**\
`interpretar_consulta_combinada()`.

**Nota**\
Punto de entrada recomendado para la UI (nombre mantenido por
compatibilidad con el resto de la app). Delega en
interpretar_consulta_combinada(), que ahora soporta cualquier
combinación de criterios (tipo de archivo, tamaño, fecha, idioma, texto
en el nombre, orden) resueltos sin LLM cuando es posible.

------------------------------------------------------------------------

### 158. `_fecha_a_timestamp()`

**Tipo:** Función interna

**Firma**

``` python
 def _fecha_a_timestamp(fecha_str: str, fin_de_dia: bool = False):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `fecha_str: str`,
`fin_de_dia: bool = False`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`strptime()`, `replace()`, `timestamp()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `fecha_str: str` - `fin_de_dia: bool = False`

------------------------------------------------------------------------

### 159. `_a_float_seguro()`

**Tipo:** Función interna

**Firma**

``` python
 def _a_float_seguro(valor) -> float | None:
```

**Qué hace**\
Sanea min_mb/max_mb antes de filtrar. El LLM a veces devuelve estos
campos como string ("5000" en vez de 5000), lo que antes tumbaba el hilo
de búsqueda con un TypeError silencioso (comparar float con str). Con
esto, un valor no convertible se descarta como None en vez de reventar
toda la búsqueda.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `valor`.

**Qué devuelve**\
`float | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`string()`, `silencioso()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `valor`

**Nota**\
Sanea min_mb/max_mb antes de filtrar. El LLM a veces devuelve estos
campos como string ("5000" en vez de 5000), lo que antes tumbaba el hilo
de búsqueda con un TypeError silencioso (comparar float con str). Con
esto, un valor no convertible se descarta como None en vez de reventar
toda la búsqueda.

------------------------------------------------------------------------

### 160. `ejecutar_filtro()`

**Tipo:** Función

**Firma**

``` python
 def ejecutar_filtro(indice: list[dict], filtro: dict) -> list[dict]:
```

**Qué hace**\
Aplica el filtro devuelto por interpretar_consulta() sobre el índice. A
diferencia de la versión anterior (un switch sobre un único campo "tipo"
que aplicaba UN solo criterio y se detenía ahí), esta versión aplica
como AND cada campo que venga presente en el filtro: extensión, texto en
el nombre, tamaño, fecha e idioma pueden estar todos activos a la vez en
la misma búsqueda. El orden (más pesados) se aplica al final, sobre el
resultado ya filtrado. Retrocompatible: un filtro con un solo campo (lo
que devolvía la versión anterior de interpretar_consulta_ia) se comporta
exactamente igual que antes.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `indice: list[dict]`,
`filtro: dict`.

**Qué devuelve**\
`list[dict]`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`interpretar_consulta()`, `anterior()`, `orden()`, `campo()`, `get()`,
`buscar_por_extension()`, `strip()`, `buscar_por_nombre()`,
`_a_float_seguro()`, `buscar_por_tamano()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `indice: list[dict]` - `filtro: dict`

**Funciones que usa o que están relacionadas**\
`interpretar_consulta()`, `buscar_por_extension()`,
`buscar_por_nombre()`, `_a_float_seguro()`, `buscar_por_tamano()`.

**Nota**\
Aplica el filtro devuelto por interpretar_consulta() sobre el índice. A
diferencia de la versión anterior (un switch sobre un único campo "tipo"
que aplicaba UN solo criterio y se detenía ahí), esta versión aplica
como AND cada campo que venga presente en el filtro: extensión, texto en
el nombre, tamaño, fecha e idioma pueden estar todos activos a la vez en
la misma búsqueda. El orden (más pesados) se aplica al final, sobre el
resultado ya filtrado. Retrocompatible: un filtro con un solo campo (lo
que devolvía la versión anterior de interpretar_consulta_ia) se comporta
exactamente igual que antes.

------------------------------------------------------------------------

### 161. `formatear_resultado_legible()`

**Tipo:** Función

**Firma**

``` python
 def formatear_resultado_legible(archivo: dict) -> str:
```

**Qué hace**\
Fila lista para pintar en la UI: nombre, tamaño y fecha legibles.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `archivo: dict`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`fromtimestamp()`, `strftime()`, `español()`, `corregir_genero()`,
`hacían()`, `PALABRAS()`, `REGLAS()`, `regular()`, `referente()`,
`real()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `archivo: dict`

**Funciones que usa o que están relacionadas**\
`corregir_genero()`.

**Nota**\
Fila lista para pintar en la UI: nombre, tamaño y fecha legibles.

------------------------------------------------------------------------

### 162. `_corregir_bienvenida()`

**Tipo:** Función interna

**Firma**

``` python
 def _corregir_bienvenida(texto: str, sexo_usuario: str) -> str:
```

**Qué hace**\
'Bienvenido/a' casi siempre es un saludo dirigido al usuario, sin verbo
ni sujeto del que colgar -\> el motor de dependencias no puede
resolverlo (no tiene cópula ni sujeto real). Se corrige aparte, como
frase fija, igual que FRASES_RARAS_BASE, pero usando el sexo real del
usuario en vez de un texto de reemplazo estático.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`sexo_usuario: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `resolverlo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `sexo_usuario: str`

**Nota**\
'Bienvenido/a' casi siempre es un saludo dirigido al usuario, sin verbo
ni sujeto del que colgar -\> el motor de dependencias no puede
resolverlo (no tiene cópula ni sujeto real). Se corrige aparte, como
frase fija, igual que FRASES_RARAS_BASE, pero usando el sexo real del
usuario en vez de un texto de reemplazo estático.

------------------------------------------------------------------------

### 163. `_reemplazar()`

**Tipo:** Función interna

**Firma**

``` python
 def _reemplazar(m):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `m`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `group()`, `lower()`, `endswith()`,
`_respetar_mayusculas()`, `sub()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `m`

**Funciones que usa o que están relacionadas**\
`_respetar_mayusculas()`.

------------------------------------------------------------------------

### 164. `_es_invariable()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_invariable(lw: str) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `lw: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `endswith()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `lw: str`

------------------------------------------------------------------------

### 165. `inflect_gender()`

**Tipo:** Función

**Firma**

``` python
 def inflect_gender(word: str, target_gender: str) -> str | None:
```

**Qué hace**\
Devuelve `word` inflexionada al género pedido ('masculino' /
'femenino'), o `word` sin cambios si ya lo tiene o es invariable.
Devuelve None si target_gender no es válido. Es una heurística por
reglas, no un analizador morfológico completo (el español no tiene una
librería de generación morfológica robusta y de código abierto
comparable a lo que existe para inglés); cubre los patrones productivos
(-o/-a, -or/-ora, -ón/-ona) y dejará intacta cualquier palabra rara que
no reconozca, que es el comportamiento seguro (mejor no tocar que
romper).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `word: str`,
`target_gender: str`.

**Qué devuelve**\
`str | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `pedido()`, `completo()`,
`productivos()`, `seguro()`, `in()`, `lower()`, `search()`,
`_es_invariable()`, `regulares()`, `endswith()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `word: str` - `target_gender: str`

**Funciones que usa o que están relacionadas**\
`_es_invariable()`.

**Nota**\
Devuelve `word` inflexionada al género pedido ('masculino' /
'femenino'), o `word` sin cambios si ya lo tiene o es invariable.
Devuelve None si target_gender no es válido. Es una heurística por
reglas, no un analizador morfológico completo (el español no tiene una
librería de generación morfológica robusta y de código abierto
comparable a lo que existe para inglés); cubre los patrones productivos
(-o/-a, -or/-ora, -ón/-ona) y dejará intacta cualquier palabra rara que
no reconozca, que es el comportamiento seguro (mejor no tocar que
romper).

------------------------------------------------------------------------

### 166. `_respetar_mayusculas()`

**Tipo:** Función interna

**Firma**

``` python
 def _respetar_mayusculas(original: str, nueva: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `original: str`,
`nueva: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `isupper()`, `upper()`, `istitle()`,
`capitalize()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `original: str` - `nueva: str`

------------------------------------------------------------------------

### 167. `_pluralizar()`

**Tipo:** Función interna

**Firma**

``` python
 def _pluralizar(palabra: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `palabra: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `endswith()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `palabra: str`

------------------------------------------------------------------------

### 168. `_singularizar()`

**Tipo:** Función interna

**Firma**

``` python
 def _singularizar(palabra: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `palabra: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `endswith()`, `PERSONA()`,
`items()`, `in()`, `update()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `palabra: str`

------------------------------------------------------------------------

### 169. `_conjugar_persona()`

**Tipo:** Función interna

**Firma**

``` python
 def _conjugar_persona(token, objetivo: str) -> str | None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `token`, `objetivo: str`.

**Qué devuelve**\
`str | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `endswith()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `token` - `objetivo: str`

------------------------------------------------------------------------

### 170. `_detectar_referente()`

**Tipo:** Función interna

**Firma**

``` python
 def _detectar_referente(token, sexo_ia: str, sexo_usuario: str):
```

**Qué hace**\
Sube por el árbol hasta el verbo que rige la cláusula del token y mira
la persona gramatical de su sujeto real para decidir si se habla de la
IA (1ra persona) o del usuario (2da persona). Sustituye a la antigua
lista de 'palabras disparadoras cercanas'.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `token`, `sexo_ia: str`,
`sexo_usuario: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `IA()`, `usuario()`, `raíz()`, `next()`, `in()`, `get()`,
`return()`, `else()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `token` - `sexo_ia: str` - `sexo_usuario: str`

**Nota**\
Sube por el árbol hasta el verbo que rige la cláusula del token y mira
la persona gramatical de su sujeto real para decidir si se habla de la
IA (1ra persona) o del usuario (2da persona). Sustituye a la antigua
lista de 'palabras disparadoras cercanas'.

------------------------------------------------------------------------

### 171. `_forzar_participio_masc_sing()`

**Tipo:** Función interna

**Firma**

``` python
 def _forzar_participio_masc_sing(forma: str) -> str | None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `forma: str`.

**Qué devuelve**\
`str | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `endswith()`, `más()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `forma: str`

------------------------------------------------------------------------

### 172. `corregir_gramatica()`

**Tipo:** Función

**Firma**

``` python
 def corregir_gramatica(texto: str, sexo_ia: str, sexo_usuario: str) -> str:
```

**Qué hace**\
Pasada única de spaCy que reemplaza a \_corregir_persona_verbal +
\_corregir_concordancia_determinante_sustantivo +
\_corregir_concordancia_atributo_copula +
\_corregir_participio_invariable + la máquina de estados de género (PASO
C) del original, todo junto.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`sexo_ia: str`, `sexo_usuario: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`género()`, `_nlp_es()`, `get()`, `any()`,
`_forzar_participio_masc_sing()`, `next()`, `in()`, `lower()`,
`_conjugar_persona()`, `_pluralizar()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `sexo_ia: str` - `sexo_usuario: str`

**Funciones que usa o que están relacionadas**\
`_forzar_participio_masc_sing()`, `_conjugar_persona()`,
`_pluralizar()`.

**Nota**\
Pasada única de spaCy que reemplaza a \_corregir_persona_verbal +
\_corregir_concordancia_determinante_sustantivo +
\_corregir_concordancia_atributo_copula +
\_corregir_participio_invariable + la máquina de estados de género (PASO
C) del original, todo junto.

------------------------------------------------------------------------

### 173. `_resolver_barras_ambiguas()`

**Tipo:** Función interna

**Firma**

``` python
 def _resolver_barras_ambiguas(texto: str, sexo_ia: str, sexo_usuario: str, nombre_usuario: str = ""):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`sexo_ia: str`, `sexo_usuario: str`, `nombre_usuario: str = ""`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `split()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `sexo_ia: str` - `sexo_usuario: str` -
`nombre_usuario: str = ""`

------------------------------------------------------------------------

### 174. `_sujeto_cercano()`

**Tipo:** Función interna

**Firma**

``` python
 def _sujeto_cercano(idx: int, ventana_palabras: int = 4) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `idx: int`,
`ventana_palabras: int = 4`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`strip()`, `lower()`, `isalpha()`, `inflect_gender()`, `in()`,
`_respetar_mayusculas()`, `append()`, `elif()`, `isupper()`,
`SequenceMatcher()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `idx: int` - `ventana_palabras: int = 4`

**Funciones que usa o que están relacionadas**\
`inflect_gender()`, `_respetar_mayusculas()`.

------------------------------------------------------------------------

### 175. `_concordancia_articulo_adjetivo()`

**Tipo:** Función interna

**Firma**

``` python
 def _concordancia_articulo_adjetivo(texto: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`split()`, `get()`, `lower()`, `strip()`, `isalpha()`, `not()`,
`inflect_gender()`, `_respetar_mayusculas()`, `append()`, `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`inflect_gender()`, `_respetar_mayusculas()`.

------------------------------------------------------------------------

### 176. `_corregir_reciprocidad()`

**Tipo:** Función interna

**Firma**

``` python
 def _corregir_reciprocidad(texto: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `sub()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 177. `corregir_genero()`

**Tipo:** Función

**Firma**

``` python
 def corregir_genero(texto: str, sexo_ia: str, sexo_usuario: str, nombre_usuario: str = "", nombre_ia: str = "", tono: str = "", mensaje_usuario: str = "") -> str:
```

**Qué hace**\
Intenta corregir o preparar una entrada problemática.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`sexo_ia: str`, `sexo_usuario: str`, `nombre_usuario: str = ""`,
`nombre_ia: str = ""`, `tono: str = ""`, `mensaje_usuario: str = ""`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `corregir_gramatica()`, `_resolver_barras_ambiguas()`,
`adjetivo()`, `_concordancia_articulo_adjetivo()`, `conocidas()`,
`items()`, `sub()`, `_corregir_bienvenida()`,
`_corregir_reciprocidad()`, `Matcher()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `sexo_ia: str` - `sexo_usuario: str` -
`nombre_usuario: str = ""` - `nombre_ia: str = ""` - `tono: str = ""` -
`mensaje_usuario: str = ""`

**Funciones que usa o que están relacionadas**\
`corregir_gramatica()`, `_resolver_barras_ambiguas()`,
`_concordancia_articulo_adjetivo()`, `_corregir_bienvenida()`,
`_corregir_reciprocidad()`.

------------------------------------------------------------------------

## 11. Ollama y Piston/Docker

**Ruta:** `services/ollama_launcher.py + services/piston_launcher.py`\
**Funciones/métodos:** 59

**Dependencias que usa este módulo:** `subprocess`, `requests`, `time`,
`model.constantes`, `os`, `utils.paths_utils`, `re`, `socket`,
`threading`, `difflib`, `json`, `html.parser`.

### 178. `verificar_modelos_descargados()`

**Tipo:** Función

**Firma**

``` python
 def verificar_modelos_descargados(url_base: str = "http://localhost:11434") -> list:
```

**Qué hace**\
Consulta qué modelos tiene Ollama descargados y devuelve la lista de los
que FALTAN de MODELOS_REQUERIDOS (lista vacía = todo completo). Se asume
que Ollama ya está activo (llamar después de que
asegurar_ollama_activo() devuelva True) -- si el servidor no responde,
devuelve MODELOS_REQUERIDOS completa, ya que no se pudo verificar nada.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`url_base: str = "http://localhost:11434"`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`MODELOS_REQUERIDOS()`, `activo()`, `asegurar_ollama_activo()`, `get()`,
`raise_for_status()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros** - `url_base: str = "http://localhost:11434"`

**Funciones que usa o que están relacionadas**\
`asegurar_ollama_activo()`.

**Nota**\
Consulta qué modelos tiene Ollama descargados y devuelve la lista de los
que FALTAN de MODELOS_REQUERIDOS (lista vacía = todo completo). Se asume
que Ollama ya está activo (llamar después de que
asegurar_ollama_activo() devuelva True) -- si el servidor no responde,
devuelve MODELOS_REQUERIDOS completa, ya que no se pudo verificar nada.

------------------------------------------------------------------------

### 179. `asegurar_ollama_activo()`

**Tipo:** Función

**Firma**

``` python
 def asegurar_ollama_activo():
```

**Qué hace**\
Verifica si el servidor de Ollama ya está respondiendo en el puerto
11434. Si no responde, lo lanza automáticamente en segundo plano de
       forma silenciosa. Devuelve: True -\> Ollama está activo y listo.
       "no_instalado" -\> No se encontró el ejecutable 'ollama' (no está
       instalado o no está en el PATH). CAMBIO: antes devolvía False aquí,
       igual que cualquier otro fallo -- ahora se distingue este caso porque es
       el único donde tiene sentido mostrarle al usuario un botón para ir a
       descargar Ollama, en vez de un error genérico. False -\> Ollama está
       instalado pero no logró levantar (timeout, puerto ocupado por otra cosa,
       etc.). NOTA: este True solo confirma que el SERVIDOR responde -- no que
       los modelos estén descargados. Llama a verificar_modelos_descargados()
       después de recibir True para saber si falta descargar algo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
Un booleano en los caminos que representan éxito o fallo.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `levantar()`,
`verificar_modelos_descargados()`, `get()`, `terminal()`, `Popen()`,
`sleep()`, `post()`, `instalador()`, `AppData()`, `exe()`.

**Qué modifica o toca**\
`archivos/carpetas`, `red o recursos externos`, `procesos externos`,
`registro por consola`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`verificar_modelos_descargados()`.

**Nota**\
Verifica si el servidor de Ollama ya está respondiendo en el puerto
11434. Si no responde, lo lanza automáticamente en segundo plano de
       forma silenciosa. Devuelve: True -\> Ollama está activo y listo.
       "no_instalado" -\> No se encontró el ejecutable 'ollama' (no está
       instalado o no está en el PATH). CAMBIO: antes devolvía False aquí,
       igual que cualquier otro fallo -- ahora se distingue este caso porque es
       el único donde tiene sentido mostrarle al usuario un botón para ir a
       descargar Ollama, en vez de un error genérico. False -\> Ollama está
       instalado pero no logró levantar (timeout, puerto ocupado por otra cosa,
       etc.). NOTA: este True solo confirma que el SERVIDOR responde -- no que
       los modelos estén descargados. Llama a verificar_modelos_descargados()
       después de recibir True para saber si falta descargar algo.

------------------------------------------------------------------------

### 180. `_docker_disponible()`

**Tipo:** Función interna

**Firma**

``` python
 def _docker_disponible() -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`run()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 181. `_piston_responde()`

**Tipo:** Función interna

**Firma**

``` python
 def _piston_responde() -> bool:
```

**Qué hace**\
Ping simple: si el contenedor ya está arriba, /runtimes responde.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`get()`.

**Qué modifica o toca**\
`red o recursos externos`.

**Parámetros**\
Ninguno.

**Nota**\
Ping simple: si el contenedor ya está arriba, /runtimes responde.

------------------------------------------------------------------------

### 182. `_levantar_contenedor()`

**Tipo:** Función interna

**Firma**

``` python
 def _levantar_contenedor() -> None:
```

**Qué hace**\
Arranca (o reutiliza, si ya está corriendo) el contenedor de Piston vía
docker-compose, apuntando el volumen de paquetes a AppData en vez de a
una ruta relativa del proyecto empaquetado.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`Arranca()`, `ruta_recurso_empaquetado()`, `exists()`, `ErrorPiston()`,
`copy()`, `run()`, `decode()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`ruta_recurso_empaquetado()`.

**Nota**\
Arranca (o reutiliza, si ya está corriendo) el contenedor de Piston vía
docker-compose, apuntando el volumen de paquetes a AppData en vez de a
una ruta relativa del proyecto empaquetado.

------------------------------------------------------------------------

### 183. `docker_disponible()`

**Tipo:** Función

**Firma**

``` python
 def docker_disponible() -> bool:
```

**Qué hace**\
Verifica si Docker está instalado y corriendo. Público (antes era
\_docker_disponible) porque app_window.py necesita consultarlo ANTES de
intentar nada, para decidir si muestra el aviso de instalación o procede
directo a levantar el contenedor.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`Público()`, `run()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros**\
Ninguno.

**Nota**\
Verifica si Docker está instalado y corriendo. Público (antes era
\_docker_disponible) porque app_window.py necesita consultarlo ANTES de
intentar nada, para decidir si muestra el aviso de instalación o procede
directo a levantar el contenedor.

------------------------------------------------------------------------

### 184. `_esperar_a_que_piston_responda()`

**Tipo:** Función interna

**Firma**

``` python
 def _esperar_a_que_piston_responda() -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `monotonic()`, `_piston_responde()`, `sleep()`,
`ErrorPiston()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_piston_responde()`.

------------------------------------------------------------------------

### 185. `_lenguajes_instalados()`

**Tipo:** Función interna

**Firma**

``` python
 def _lenguajes_instalados() -> set:
```

**Qué hace**\
Devuelve el set de (language, version) YA instalados en el contenedor --
Piston distingue paquetes por versión exacta, así que la comparación
también debe ser exacta.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`set`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `de()`, `get()`,
`raise_for_status()`.

**Qué modifica o toca**\
`red o recursos externos`.

**Parámetros**\
Ninguno.

**Nota**\
Devuelve el set de (language, version) YA instalados en el contenedor --
Piston distingue paquetes por versión exacta, así que la comparación
también debe ser exacta.

------------------------------------------------------------------------

### 186. `piston_ya_listo()`

**Tipo:** Función

**Firma**

``` python
 def piston_ya_listo() -> bool:
```

**Qué hace**\
Verifica SOLO estado local (sin instalar nada): ¿el contenedor responde
Y ya tiene todos los paquetes requeridos? Se usa para decidir si hace
falta mostrar el diálogo de instalación o no.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `local()`, `_piston_responde()`,
`_lenguajes_instalados()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_piston_responde()`, `_lenguajes_instalados()`.

**Nota**\
Verifica SOLO estado local (sin instalar nada): ¿el contenedor responde
Y ya tiene todos los paquetes requeridos? Se usa para decidir si hace
falta mostrar el diálogo de instalación o no.

------------------------------------------------------------------------

### 187. `iniciar_piston()`

**Tipo:** Función

**Firma**

``` python
 def iniciar_piston(callback_progreso=None) -> None:
```

**Qué hace**\
Levanta Docker+Piston y, si hace falta, instala los paquetes que todavía
no estén presentes. callback_progreso(mensaje: str) se llama en cada
etapa relevante para que la UI muestre un diálogo de carga en vez de
congelarse -- mismo contrato que descargar_modelo_voz().

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `callback_progreso=None`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Apoya su trabajo en `callback_progreso()`,
`descargar_modelo_voz()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros** - `callback_progreso=None`

**Funciones que usa o que están relacionadas**\
`descargar_modelo_voz()`.

**Nota**\
Levanta Docker+Piston y, si hace falta, instala los paquetes que todavía
no estén presentes. callback_progreso(mensaje: str) se llama en cada
etapa relevante para que la UI muestre un diálogo de carga en vez de
congelarse -- mismo contrato que descargar_modelo_voz().

------------------------------------------------------------------------

### 188. `avisar()`

**Tipo:** Función

**Firma**

``` python
 def avisar(mensaje: str):
```

**Qué hace**\
" web_search.py -------------- Módulo ligero para obtener contexto
factual REAL de internet. No usa ningún modelo local ni GPU: son solo
llamadas HTTP livianas (requests). El costo computacional en tu equipo
es prácticamente cero; lo único que puede tardar es la latencia de red,
por eso los timeouts son cortos (no queremos que una búsqueda lenta
trabe el flujo de chat).
--------------------------------------------------------------------
CAMBIOS EN ESTA VERSIÓN (resumen): 1. Wikipedia ES ya no prueba un solo
candidato (antes: srlimit=1). Ahora pide varios y los prueba EN ORDEN
hasta encontrar uno relevante, en vez de rendirse si el primero no
calzaba con el término buscado. 2. DuckDuckGo ya no devuelve el PRIMER
resultado que pasa los filtros (el orden de ddgs no es estable entre
búsquedas, es scraping sin API oficial). Ahora se recolectan TODOS los
candidatos válidos y se puntúan con una heurística (longitud razonable,
solapamiento de palabras con el término, dominio confiable) para elegir
siempre el mismo tipo de candidato sin importar en qué orden haya
llegado desde DDG. 3. El filtro "solo español" ya no descarta todo sin
dejar respaldo. Si no hay NADA decente en español (común en temas de
nicho: videojuegos, anime, etc.), como último recurso se acepta una
fuente en inglés y se marca con un prefijo interno "\[EN\]" para que
quien arme el prompt (ia_agent.py) le pida al modelo traducir en vez de
solo repetir el texto en inglés. 4. PERSISTENCIA EN DISCO PARA LO
FACTUAL (data/info_aprendida.json), CON COMPARACIÓN DE CALIDAD EN VEZ DE
"GANA EL PRIMERO QUE LLEGUE": - Con internet disponible, SIEMPRE se hace
la búsqueda real (ya no se corta apenas hay algo guardado localmente --
eso dejaba datos que sí cambian, como un cargo público, congelados para
siempre en la primera respuesta guardada). - Si había algo guardado para
ese término, el resultado nuevo se COMPARA contra el guardado con una
heurística de calidad de texto (\_puntuar_calidad_texto) y se conserva
el que puntúe más alto. Esto es clave para casos como corregir
manualmente en el archivo una respuesta mala que trajo DDG (ej. Litleo):
esa corrección sigue ganando si internet vuelve a traer basura, pero si
internet trae algo genuinamente mejor (o el dato cambió de verdad), se
actualiza solo. - Sin internet, se usa directamente lo guardado en
data/info_aprendida.json (por coincidencia de término, no exacta), sin
comparar -- no hay con qué. - Sin internet Y sin nada guardado, se
devuelve "" (no se encontró nada, ni en línea ni localmente).
Importante: esta heurística mide qué tan completo/bien formado se ve un
texto, NO qué tan actualizado está. Para datos con fecha de caducidad
real (cargos públicos, cifras que cambian seguido) lo ideal a futuro
sería un TTL corto como el que ya tiene el tipo de cambio de monedas, en
vez de depender de esta comparación. El caché en memoria con TTL se
conserva ÚNICAMENTE para el tipo de cambio de monedas
(\_cache_contexto), porque ahí sí tiene sentido refrescar cada cierto
tiempo en vez de guardar para siempre en disco. 5. FIX ESPECÍFICO DE
RECETAS (ingrediente sin nombre + receta con tips/comentarios pegados):
a) `_ExtractorTextoPlano` ahora también recupera el atributo alt="" de
las `<img>`{=html}. Varios sitios de recetas (sobre todo los
patrocinados por una marca) muestran el nombre de un ingrediente de
marca como un logo/imagen en vez de texto plano (ej.
`<img alt="chocolate ABUELITA®">`{=html}). Como HTMLParser.handle_data()
nunca ve el contenido de una imagen, ese nombre desaparecía por completo
y el ingrediente quedaba con la cantidad pero sin nombre ("200 gramos
de" y nada más). Ahora ese alt se inserta como texto normal, en el mismo
punto del documento donde aparece la imagen. b) `_PATRON_PASO_NUMERADO`
ahora captura el número real del paso (antes solo se usaba la POSICIÓN
del match, el dígito en sí se descartaba). `_parsear_pasos` corta la
lista de pasos en cuanto el número deja de ser ascendente (1, 2, 3...)
-- la señal más confiable de que ya se dejó la lista de preparación y se
entró a otra lista numerada de la misma página (tips, tabla de
sustituciones, etc.), sin depender de adivinar la frase exacta con la
que cada sitio distinto anuncia esa siguiente sección (eso seguía
fallando en algunos sitios y dejaba pasar "tips" como si fueran pasos 8,
9, 10...). El resto de la búsqueda general (Wikipedia, DuckDuckGo,
monedas, unidades) no se tocó. NOTA: `obtener_receta_estructurada` (más
abajo) todavía sigue el flujo VIEJO (internet primero, info_aprendida
solo como respaldo si falla o no hay internet, sin comparación de
calidad). No se tocó porque no fue parte de lo pedido en este cambio --
si más adelante quieres que las recetas también comparen calidad como lo
factual, es el mismo ajuste aplicado ahí.
--------------------------------------------------------------------.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `callback_progreso()`,
`_docker_disponible()`, `ErrorPiston()`, `código()`,
`_levantar_contenedor()`, `_esperar_a_que_piston_responda()`,
`_lenguajes_instalados()`, `post()`, `grandes()`, `in()`.

**Qué modifica o toca**\
`red o recursos externos`, `procesos externos`, `hilos/eventos`,
`registro por consola`.

**Parámetros** - `mensaje: str`

**Funciones que usa o que están relacionadas**\
`_docker_disponible()`, `_levantar_contenedor()`,
`_esperar_a_que_piston_responda()`, `_lenguajes_instalados()`.

**Nota**\
" web_search.py -------------- Módulo ligero para obtener contexto
factual REAL de internet. No usa ningún modelo local ni GPU: son solo
llamadas HTTP livianas (requests). El costo computacional en tu equipo
es prácticamente cero; lo único que puede tardar es la latencia de red,
por eso los timeouts son cortos (no queremos que una búsqueda lenta
trabe el flujo de chat).
--------------------------------------------------------------------
CAMBIOS EN ESTA VERSIÓN (resumen): 1. Wikipedia ES ya no prueba un solo
candidato (antes: srlimit=1). Ahora pide varios y los prueba EN ORDEN
hasta encontrar uno relevante, en vez de rendirse si el primero no
calzaba con el término buscado. 2. DuckDuckGo ya no devuelve el PRIMER
resultado que pasa los filtros (el orden de ddgs no es estable entre
búsquedas, es scraping sin API oficial). Ahora se recolectan TODOS los
candidatos válidos y se puntúan con una heurística (longitud razonable,
solapamiento de palabras con el término, dominio confiable) para elegir
siempre el mismo tipo de candidato sin importar en qué orden haya
llegado desde DDG. 3. El filtro "solo español" ya no descarta todo sin
dejar respaldo. Si no hay NADA decente en español (común en temas de
nicho: videojuegos, anime, etc.), como último recurso se acepta una
fuente en inglés y se marca con un prefijo interno "\[EN\]" para que
quien arme el prompt (ia_agent.py) le pida al modelo traducir en vez de
solo repetir el texto en inglés. 4. PERSISTENCIA EN DISCO PARA LO
FACTUAL (data/info_aprendida.json), CON COMPARACIÓN DE CALIDAD EN VEZ DE
"GANA EL PRIMERO QUE LLEGUE": - Con internet disponible, SIEMPRE se hace
la búsqueda real (ya no se corta apenas hay algo guardado localmente --
eso dejaba datos que sí cambian, como un cargo público, congelados para
siempre en la primera respuesta guardada). - Si había algo guardado para
ese término, el resultado nuevo se COMPARA contra el guardado con una
heurística de calidad de texto (\_puntuar_calidad_texto) y se conserva
el que puntúe más alto. Esto es clave para casos como corregir
manualmente en el archivo una respuesta mala que trajo DDG (ej. Litleo):
esa corrección sigue ganando si internet vuelve a traer basura, pero si
internet trae algo genuinamente mejor (o el dato cambió de verdad), se
actualiza solo. - Sin internet, se usa directamente lo guardado en
data/info_aprendida.json (por coincidencia de término, no exacta), sin
comparar -- no hay con qué. - Sin internet Y sin nada guardado, se
devuelve "" (no se encontró nada, ni en línea ni localmente).
Importante: esta heurística mide qué tan completo/bien formado se ve un
texto, NO qué tan actualizado está. Para datos con fecha de caducidad
real (cargos públicos, cifras que cambian seguido) lo ideal a futuro
sería un TTL corto como el que ya tiene el tipo de cambio de monedas, en
vez de depender de esta comparación. El caché en memoria con TTL se
conserva ÚNICAMENTE para el tipo de cambio de monedas
(\_cache_contexto), porque ahí sí tiene sentido refrescar cada cierto
tiempo en vez de guardar para siempre en disco. 5. FIX ESPECÍFICO DE
RECETAS (ingrediente sin nombre + receta con tips/comentarios pegados):
a) `_ExtractorTextoPlano` ahora también recupera el atributo alt="" de
las `<img>`{=html}. Varios sitios de recetas (sobre todo los
patrocinados por una marca) muestran el nombre de un ingrediente de
marca como un logo/imagen en vez de texto plano (ej.
`<img alt="chocolate ABUELITA®">`{=html}). Como HTMLParser.handle_data()
nunca ve el contenido de una imagen, ese nombre desaparecía por completo
y el ingrediente quedaba con la cantidad pero sin nombre ("200 gramos
de" y nada más). Ahora ese alt se inserta como texto normal, en el mismo
punto del documento donde aparece la imagen. b) `_PATRON_PASO_NUMERADO`
ahora captura el número real del paso (antes solo se usaba la POSICIÓN
del match, el dígito en sí se descartaba). `_parsear_pasos` corta la
lista de pasos en cuanto el número deja de ser ascendente (1, 2, 3...)
-- la señal más confiable de que ya se dejó la lista de preparación y se
entró a otra lista numerada de la misma página (tips, tabla de
sustituciones, etc.), sin depender de adivinar la frase exacta con la
que cada sitio distinto anuncia esa siguiente sección (eso seguía
fallando en algunos sitios y dejaba pasar "tips" como si fueran pasos 8,
9, 10...). El resto de la búsqueda general (Wikipedia, DuckDuckGo,
monedas, unidades) no se tocó. NOTA: `obtener_receta_estructurada` (más
abajo) todavía sigue el flujo VIEJO (internet primero, info_aprendida
solo como respaldo si falla o no hay internet, sin comparación de
calidad). No se tocó porque no fue parte de lo pedido en este cambio --
si más adelante quieres que las recetas también comparen calidad como lo
factual, es el mismo ajuste aplicado ahí.
--------------------------------------------------------------------

------------------------------------------------------------------------

### 189. `_termino_parece_valido()`

**Tipo:** Función interna

**Firma**

``` python
 def _termino_parece_valido(termino: str) -> bool:
```

**Qué hace**\
Filtra términos mal formados antes de guardarlos en o compararlos contra
info_aprendida.json -- típicamente restos de una transcripción de voz
cortada ('¿ spore', 'hola zerai. ¿'). Si esto se persiste, contamina
futuras búsquedas por similitud (ver caso Talmud). No valida idioma ni
sentido, solo descarta lo obviamente roto: - vacío o solo signos de
puntuación sueltos - muy corto para ser una consulta real (menos de 3
letras/dígitos) - un "¿" o "¡" de apertura sin su cierre correspondiente
en el mismo término -- señal típica de frase cortada a la mitad.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `cortada()`, `similitud()`, `real()`,
`strip()`, `match()`, `sub()`, `lower()`, `or()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `termino: str`

**Nota**\
Filtra términos mal formados antes de guardarlos en o compararlos contra
info_aprendida.json -- típicamente restos de una transcripción de voz
cortada ('¿ spore', 'hola zerai. ¿'). Si esto se persiste, contamina
futuras búsquedas por similitud (ver caso Talmud). No valida idioma ni
sentido, solo descarta lo obviamente roto: - vacío o solo signos de
puntuación sueltos - muy corto para ser una consulta real (menos de 3
letras/dígitos) - un "¿" o "¡" de apertura sin su cierre correspondiente
en el mismo término -- señal típica de frase cortada a la mitad

------------------------------------------------------------------------

### 190. `_contar_palabras_extra()`

**Tipo:** Función interna

**Firma**

``` python
 def _contar_palabras_extra(termino: str, href: str) -> int:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`,
`href: str`.

**Qué devuelve**\
`int`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `findall()`, `lower()`, `sub()`,
`in()`, `fullmatch()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `termino: str` - `href: str`

------------------------------------------------------------------------

### 191. `_limpiar_termino_receta()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_termino_receta(consulta: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `_limpiar_termino()`, `findall()`,
`lower()`, `join()`, `strip()`, `REAL()`, `búsqueda()`, `página()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str`

**Funciones que usa o que están relacionadas**\
`_limpiar_termino()`.

------------------------------------------------------------------------

### 192. `__init__()`

**Tipo:** Función interna

**Firma**

``` python
 def __init__(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Ejecuta la lógica propia de la operación y entrega
el resultado al código que la llamó.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 193. `handle_starttag()`

**Tipo:** Función

**Firma**

``` python
 def handle_starttag(self, tag, attrs):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `tag`, `attrs`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `append()`, `get()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `tag` - `attrs`

------------------------------------------------------------------------

### 194. `handle_endtag()`

**Tipo:** Función

**Firma**

``` python
 def handle_endtag(self, tag):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `tag`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `pop()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `tag`

------------------------------------------------------------------------

### 195. `handle_data()`

**Tipo:** Función

**Firma**

``` python
 def handle_data(self, data):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `data`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `append()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `data`

------------------------------------------------------------------------

### 196. `obtener_texto()`

**Tipo:** Función

**Firma**

``` python
 def obtener_texto(self) -> str:
```

**Qué hace**\
Obtiene un dato o estado calculado por el módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 197. `_extraer_texto_pagina()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_texto_pagina(url: str, timeout: float = 5.0) -> str:
```

**Qué hace**\
Descarga la página y devuelve su texto visible real (sin
nav/menu/footer).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `url: str`,
`timeout: float = 5.0`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`real()`, `get()`, `_ExtractorTextoPlano()`, `feed()`,
`obtener_texto()`, `sub()`, `type()`, `compile()`, `unidad()`, `paso()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros** - `url: str` - `timeout: float = 5.0`

**Funciones que usa o que están relacionadas**\
`obtener_texto()`.

**Nota**\
Descarga la página y devuelve su texto visible real (sin
nav/menu/footer).

------------------------------------------------------------------------

### 198. `_parsear_pasos()`

**Tipo:** Función interna

**Firma**

``` python
 def _parsear_pasos(texto: str) -> list:
```

**Qué hace**\
ANTES: se tomaban TODAS las posiciones de números encontrados en el
texto como fronteras entre pasos, sin importar el valor del número. Si
el sitio tenía, después del último paso real, otra lista numerada (tips,
sustituciones, etc.) que también arrancaba con "1.", "2."..., esos ítems
se colaban como si fueran pasos 8, 9, 10... de la receta. AHORA: los
pasos reales de preparación SIEMPRE van en orden ascendente (1, 2,
3...). En cuanto el número deja de subir (se reinicia o se repite), se
corta ahí -- es la señal más confiable de que ya se dejó la lista de
preparación, sin depender de adivinar la frase exacta con la que cada
sitio distinto anuncia la siguiente sección.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`numerada()`, `ascendente()`, `subir()`, `finditer()`, `group()`,
`strip()`, `start()`, `append()`, `sub()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`start()`.

**Nota**\
ANTES: se tomaban TODAS las posiciones de números encontrados en el
texto como fronteras entre pasos, sin importar el valor del número. Si
el sitio tenía, después del último paso real, otra lista numerada (tips,
sustituciones, etc.) que también arrancaba con "1.", "2."..., esos ítems
se colaban como si fueran pasos 8, 9, 10... de la receta. AHORA: los
pasos reales de preparación SIEMPRE van en orden ascendente (1, 2,
3...). En cuanto el número deja de subir (se reinicia o se repite), se
corta ahí -- es la señal más confiable de que ya se dejó la lista de
preparación, sin depender de adivinar la frase exacta con la que cada
sitio distinto anuncia la siguiente sección.

------------------------------------------------------------------------

### 199. `_parsear_ingredientes()`

**Tipo:** Función interna

**Firma**

``` python
 def _parsear_ingredientes(texto_antes_de_pasos: str) -> list:
```

**Qué hace**\
Antes dividía por ' ' y exigía la cantidad EN LA MISMA línea que el
nombre del ingrediente. Eso perdía ingredientes cuando el extractor de
HTML metía un salto de línea entre la cantidad y el nombre (ej. marcas
en `<sup>`{=html}/`<span>`{=html} separado: '200 gramos de' 'chocolate
Abuelita®'). Ahora se usan las posiciones de las cantidades como
frontera entre un ingrediente y el siguiente, sobre el texto aplanado
(sin depender de dónde cayeron los saltos de línea).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`texto_antes_de_pasos: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`nombre()`, `aplanado()`, `sub()`, `strip()`, `start()`, `finditer()`,
`append()`, `rsplit()`, `lower()`, `add()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto_antes_de_pasos: str`

**Funciones que usa o que están relacionadas**\
`start()`.

**Nota**\
Antes dividía por ' ' y exigía la cantidad EN LA MISMA línea que el
nombre del ingrediente. Eso perdía ingredientes cuando el extractor de
HTML metía un salto de línea entre la cantidad y el nombre (ej. marcas
en `<sup>`{=html}/`<span>`{=html} separado: '200 gramos de' 'chocolate
Abuelita®'). Ahora se usan las posiciones de las cantidades como
frontera entre un ingrediente y el siguiente, sobre el texto aplanado
(sin depender de dónde cayeron los saltos de línea).

------------------------------------------------------------------------

### 200. `_recortar_a_seccion_receta()`

**Tipo:** Función interna

**Firma**

``` python
 def _recortar_a_seccion_receta(texto: str) -> str:
```

**Qué hace**\
Corta el texto en el primer indicio de que la página pasó de la receta a
otra sección (tips, nutrición, FAQ, comentarios, recetas
relacionadas...). Sin esto, cualquier lista numerada de esas secciones
se colaba como si fueran más 'pasos' de la preparación. Esta es la
PRIMERA línea de defensa (barata, por texto); la segunda línea es el
corte por reinicio de numeración dentro de `_parsear_pasos`, que actúa
como respaldo cuando el sitio anuncia esa sección con otra frase.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `sección()`, `defensa()`, `search()`,
`start()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`start()`.

**Nota**\
Corta el texto en el primer indicio de que la página pasó de la receta a
otra sección (tips, nutrición, FAQ, comentarios, recetas
relacionadas...). Sin esto, cualquier lista numerada de esas secciones
se colaba como si fueran más 'pasos' de la preparación. Esta es la
PRIMERA línea de defensa (barata, por texto); la segunda línea es el
corte por reinicio de numeración dentro de `_parsear_pasos`, que actúa
como respaldo cuando el sitio anuncia esa sección con otra frase.

------------------------------------------------------------------------

### 201. `_parsear_receta_estructurada()`

**Tipo:** Función interna

**Firma**

``` python
 def _parsear_receta_estructurada(texto_pagina: str) -> dict:
```

**Qué hace**\
Usa las posiciones REALES de los pasos numerados como frontera para
separar ingredientes de preparación -- en vez de dejar que el LLM (poco
confiable con listas largas) intente reformatear/parafrasear.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto_pagina: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `LLM()`, `start()`, `finditer()`,
`_parsear_ingredientes()`, `_recortar_a_seccion_receta()`,
`_parsear_pasos()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto_pagina: str`

**Funciones que usa o que están relacionadas**\
`start()`, `_parsear_ingredientes()`, `_recortar_a_seccion_receta()`,
`_parsear_pasos()`.

**Nota**\
Usa las posiciones REALES de los pasos numerados como frontera para
separar ingredientes de preparación -- en vez de dejar que el LLM (poco
confiable con listas largas) intente reformatear/parafrasear.

------------------------------------------------------------------------

### 202. `_parece_receta_valida_estricta()`

**Tipo:** Función interna

**Firma**

``` python
 def _parece_receta_valida_estricta(texto: str) -> bool:
```

**Qué hace**\
Antes bastaba con muchas cantidades (num_cantidades \>= 3), lo que
aceptaba tablas de proporciones/comparativas sin pasos reales. Ahora se
exige que ADEMÁS haya una secuencia real de pasos numerados --- una
receta usable siempre los tiene, un artículo editorial no.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `cantidades()`, `findall()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Antes bastaba con muchas cantidades (num_cantidades \>= 3), lo que
aceptaba tablas de proporciones/comparativas sin pasos reales. Ahora se
exige que ADEMÁS haya una secuencia real de pasos numerados --- una
receta usable siempre los tiene, un artículo editorial no.

------------------------------------------------------------------------

### 203. `_extraer_seccion_receta()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_seccion_receta(texto: str, max_chars: int = 1600) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`max_chars: int = 1600`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `search()`, `start()`, `strip()`,
`RECORTE()`, `_parece_receta_valida_estricta()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `max_chars: int = 1600`

**Funciones que usa o que están relacionadas**\
`start()`, `_parece_receta_valida_estricta()`.

------------------------------------------------------------------------

### 204. `obtener_receta_estructurada()`

**Tipo:** Función

**Firma**

``` python
 def obtener_receta_estructurada(consulta: str) -> dict:
```

**Qué hace**\
Obtiene un dato o estado calculado por el módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `_limpiar_termino_receta()`,
`_buscar_en_info_aprendida()`, `loads()`, `verificar_conexion()`,
`in()`, `extend()`, `_recolectar_candidatos_ddg()`, `sort()`, `add()`,
`_extraer_texto_pagina()`.

**Qué modifica o toca**\
`JSON`, `registro por consola`.

**Parámetros** - `consulta: str`

**Funciones que usa o que están relacionadas**\
`_limpiar_termino_receta()`, `_buscar_en_info_aprendida()`,
`verificar_conexion()`, `_recolectar_candidatos_ddg()`,
`_extraer_texto_pagina()`.

------------------------------------------------------------------------

### 205. `_parece_lista_palabras_clave()`

**Tipo:** Función interna

**Firma**

``` python
 def _parece_lista_palabras_clave(texto: str) -> bool:
```

**Qué hace**\
Detecta bloques de 'palabras clave' de SEO (listas separadas por comas
sin oraciones reales), como 'Keywords: X, Y, Z, W...'.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `SEO()`, `lower()`, `strip()`,
`startswith()`, `count()`, `rstrip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Detecta bloques de 'palabras clave' de SEO (listas separadas por comas
sin oraciones reales), como 'Keywords: X, Y, Z, W...'.

------------------------------------------------------------------------

### 206. `_construir_patron_conversion()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_patron_conversion():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Apoya su trabajo en `keys()`, `join()`, `escape()`,
`compile()`, `b()`, `intento()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 207. `verificar_conexion()`

**Tipo:** Función

**Firma**

``` python
 def verificar_conexion(host: str = "8.8.8.8", puerto: int = 53, timeout: float = 1.5) -> bool:
```

**Qué hace**\
Comprueba una condición o el estado de un recurso.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `host: str = "8.8.8.8"`,
`puerto: int = 53`, `timeout: float = 1.5`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Usa bloques `with`
para gestionar recursos de forma controlada. - Protege parte del estado
compartido frente a accesos simultáneos. - Aprovecha o actualiza una
caché para evitar trabajo repetido. - Apoya su trabajo en
`setdefaulttimeout()`, `socket()`, `connect()`, `MEMORIA()`, `corto()`,
`factual()`, `Lock()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `host: str = "8.8.8.8"` - `puerto: int = 53` -
`timeout: float = 1.5`

------------------------------------------------------------------------

### 208. `_cache_obtener()`

**Tipo:** Función interna

**Firma**

``` python
 def _cache_obtener(clave: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `clave: str`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `monotonic()`, `get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `clave: str`

------------------------------------------------------------------------

### 209. `_cache_guardar()`

**Tipo:** Función interna

**Firma**

``` python
 def _cache_guardar(clave: str, valor, ttl: int) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `clave: str`, `valor`,
`ttl: int`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `monotonic()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `clave: str` - `valor` - `ttl: int`

------------------------------------------------------------------------

### 210. `_convertir_unidad()`

**Tipo:** Función interna

**Firma**

``` python
 def _convertir_unidad(cantidad: float, origen: str, destino: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `cantidad: float`,
`origen: str`, `destino: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `rstrip()`, `equivale()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `cantidad: float` - `origen: str` - `destino: str`

------------------------------------------------------------------------

### 211. `_convertir_moneda()`

**Tipo:** Función interna

**Firma**

``` python
 def _convertir_moneda(cantidad: float, origen: str, destino: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `cantidad: float`,
`origen: str`, `destino: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Aprovecha o actualiza una
caché para evitar trabajo repetido. - Apoya su trabajo en
`_cache_obtener()`, `get()`, `_cache_guardar()`, `equivale()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros** - `cantidad: float` - `origen: str` - `destino: str`

**Funciones que usa o que están relacionadas**\
`_cache_obtener()`, `_cache_guardar()`.

------------------------------------------------------------------------

### 212. `intentar_conversion()`

**Tipo:** Función

**Firma**

``` python
 def intentar_conversion(consulta: str) -> str:
```

**Qué hace**\
Detecta y resuelve conversiones de unidades (matemática pura, sin red) o
de monedas (requiere una consulta rápida a una API de tipo de cambio).
Devuelve texto listo para usar como dato verificado, o '' si no aplica.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Protege parte del estado compartido frente a accesos
simultáneos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `unidades()`, `monedas()`, `lower()`,
`search()`, `groups()`, `replace()`, `_convertir_unidad()`,
`_convertir_moneda()`, `PERMANENTE()`, `término()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `consulta: str`

**Funciones que usa o que están relacionadas**\
`_convertir_unidad()`, `_convertir_moneda()`.

**Nota**\
Detecta y resuelve conversiones de unidades (matemática pura, sin red) o
de monedas (requiere una consulta rápida a una API de tipo de cambio).
Devuelve texto listo para usar como dato verificado, o '' si no aplica.

------------------------------------------------------------------------

### 213. `_cargar_info_aprendida()`

**Tipo:** Función interna

**Firma**

``` python
 def _cargar_info_aprendida() -> dict:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Usa bloques `with` para
gestionar recursos de forma controlada. - Apoya su trabajo en
`exists()`, `load()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`, `registro por consola`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 214. `_guardar_info_aprendida_disco()`

**Tipo:** Función interna

**Firma**

``` python
 def _guardar_info_aprendida_disco(datos: dict) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `datos: dict`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Usa bloques `with`
para gestionar recursos de forma controlada. - Apoya su trabajo en
`makedirs()`, `dirname()`, `dump()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`, `registro por consola`.

**Parámetros** - `datos: dict`

------------------------------------------------------------------------

### 215. `_guardar_dato_aprendido()`

**Tipo:** Función interna

**Firma**

``` python
 def _guardar_dato_aprendido(termino: str, contexto: str) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`,
`contexto: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Usa bloques `with` para gestionar recursos de forma
controlada. - Protege parte del estado compartido frente a accesos
simultáneos. - Apoya su trabajo en `_cargar_info_aprendida()`,
`cualquiera()`, `next()`, `iter()`, `_guardar_info_aprendida_disco()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `termino: str` - `contexto: str`

**Funciones que usa o que están relacionadas**\
`_cargar_info_aprendida()`, `_guardar_info_aprendida_disco()`.

------------------------------------------------------------------------

### 216. `_buscar_en_info_aprendida()`

**Tipo:** Función interna

**Firma**

``` python
 def _buscar_en_info_aprendida(termino: str) -> str:
```

**Qué hace**\
Busca el término guardado, primero exacto y luego por similitud (mismo
criterio que ya se usa para validar candidatos de Wikipedia: similitud
de texto O solapamiento de palabras clave).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Usa
bloques `with` para gestionar recursos de forma controlada. - Protege
parte del estado compartido frente a accesos simultáneos. - Normaliza
texto antes de algunas comparaciones o búsquedas.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `termino: str`

**Funciones que usa o que están relacionadas**\
`_cargar_info_aprendida()`.

**Nota**\
Busca el término guardado, primero exacto y luego por similitud (mismo
criterio que ya se usa para validar candidatos de Wikipedia: similitud
de texto O solapamiento de palabras clave).

------------------------------------------------------------------------

### 217. `_parece_opinion_personal()`

**Tipo:** Función interna

**Firma**

``` python
 def _parece_opinion_personal(texto: str) -> bool:
```

**Qué hace**\
Descarta snippets de narrativa/opinión personal (blogs de 'mi
experiencia viviendo en X') en vez de datos objetivos --- pueden ser
subjetivos, no verificados, y hasta difamatorios sobre lugares reales.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `personal()`, `search()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Descarta snippets de narrativa/opinión personal (blogs de 'mi
experiencia viviendo en X') en vez de datos objetivos --- pueden ser
subjetivos, no verificados, y hasta difamatorios sobre lugares reales.

------------------------------------------------------------------------

### 218. `_parece_spam_o_anuncio()`

**Tipo:** Función interna

**Firma**

``` python
 def _parece_spam_o_anuncio(texto: str) -> bool:
```

**Qué hace**\
Descarta resultados tipo anuncio/SEO-spam (hashtags, listas de keywords)
en vez de contenido informativo real.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `spam()`, `search()`, `count()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Descarta resultados tipo anuncio/SEO-spam (hashtags, listas de keywords)
en vez de contenido informativo real.

------------------------------------------------------------------------

### 219. `_es_boilerplate_navegacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_boilerplate_navegacion(texto: str) -> bool:
```

**Qué hace**\
Detecta menús de navegación de sitios (Wikipedia u otros) en vez de
contenido real.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sitios()`, `lower()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Detecta menús de navegación de sitios (Wikipedia u otros) en vez de
contenido real.

------------------------------------------------------------------------

### 220. `_limpiar_termino()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_termino(consulta: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `strip()`, `inicio()`,
`sub()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `consulta: str`

------------------------------------------------------------------------

### 221. `_limpiar_texto_extraido()`

**Tipo:** Función interna

**Firma**

``` python
 def _limpiar_texto_extraido(texto: str) -> str:
```

**Qué hace**\
Limpia el texto de basura como menús, estadísticas repetitivas o
referencias.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `sub()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Limpia el texto de basura como menús, estadísticas repetitivas o
referencias.

------------------------------------------------------------------------

### 222. `_es_snippet_en_espanol()`

**Tipo:** Función interna

**Firma**

``` python
 def _es_snippet_en_espanol(texto: str) -> bool:
```

**Qué hace**\
Heurística barata para descartar snippets en inglés o sin señales claras
de idioma.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `lower()`, `count()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Heurística barata para descartar snippets en inglés o sin señales claras
de idioma.

------------------------------------------------------------------------

### 223. `_validar_relevancia_wikipedia()`

**Tipo:** Función interna

**Firma**

``` python
 def _validar_relevancia_wikipedia(termino: str, titulo: str, extracto: str) -> bool:
```

**Qué hace**\
ANTES se comparaba SOLO el título contra el término buscado con difflib,
y si la similitud de caracteres era baja, se descartaba el candidato
(aunque el artículo sí hablara del tema, con un título distinto:
sinónimos, nombres oficiales, títulos en otro registro, etc.). AHORA
aceptamos el candidato si CUALQUIERA de estas dos señales es fuerte: -
el título se parece razonablemente al término buscado (como antes), o -
las palabras clave del término aparecen en el título o el inicio del
extracto (evidencia de que el artículo sí trata el tema buscado, aunque
el título en sí no sea parecido carácter a carácter).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`,
`titulo: str`, `extracto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `candidato()`, `buscado()`,
`extracto()`, `SequenceMatcher()`, `lower()`, `ratio()`, `findall()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `termino: str` - `titulo: str` - `extracto: str`

**Nota**\
ANTES se comparaba SOLO el título contra el término buscado con difflib,
y si la similitud de caracteres era baja, se descartaba el candidato
(aunque el artículo sí hablara del tema, con un título distinto:
sinónimos, nombres oficiales, títulos en otro registro, etc.). AHORA
aceptamos el candidato si CUALQUIERA de estas dos señales es fuerte: -
el título se parece razonablemente al término buscado (como antes), o -
las palabras clave del término aparecen en el título o el inicio del
extracto (evidencia de que el artículo sí trata el tema buscado, aunque
el título en sí no sea parecido carácter a carácter).

------------------------------------------------------------------------

### 224. `_buscar_wikipedia()`

**Tipo:** Función interna

**Firma**

``` python
 def _buscar_wikipedia(termino: str, max_candidatos: int = 4) -> str:
```

**Qué hace**\
Busca en Wikipedia ES y prueba VARIOS candidatos en orden, no solo el
primero. Antes, si el resultado #1 que traía MediaWiki no calzaba con el
término (ej. "lilligant" -\> "Jugabilidad de Pokémon"), se descartaba
TODO sin intentar con el #2 o #3, que podían ser mejores. Ojo: esto no
garantiza encontrar algo cuando genuinamente no existe un buen artículo
en Wikipedia ES para el término (ese sigue siendo el caso real de
"lilligant": la fuente correcta era un wiki especializado de Pokémon, no
Wikipedia). Lo que sí evita es descartar de forma prematura los casos
donde el candidato correcto SÍ estaba, solo que en la posición 2 o 3 de
los resultados.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`,
`max_candidatos: int = 4`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `término()`, `get()`,
`_validar_relevancia_wikipedia()`, `_limpiar_texto_extraido()`,
`candidato()`, `type()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros** - `termino: str` - `max_candidatos: int = 4`

**Funciones que usa o que están relacionadas**\
`_validar_relevancia_wikipedia()`, `_limpiar_texto_extraido()`.

**Nota**\
Busca en Wikipedia ES y prueba VARIOS candidatos en orden, no solo el
primero. Antes, si el resultado #1 que traía MediaWiki no calzaba con el
término (ej. "lilligant" -\> "Jugabilidad de Pokémon"), se descartaba
TODO sin intentar con el #2 o #3, que podían ser mejores. Ojo: esto no
garantiza encontrar algo cuando genuinamente no existe un buen artículo
en Wikipedia ES para el término (ese sigue siendo el caso real de
"lilligant": la fuente correcta era un wiki especializado de Pokémon, no
Wikipedia). Lo que sí evita es descartar de forma prematura los casos
donde el candidato correcto SÍ estaba, solo que en la posición 2 o 3 de
los resultados.

------------------------------------------------------------------------

### 225. `_puntuar_candidato_ddg()`

**Tipo:** Función interna

**Firma**

``` python
 def _puntuar_candidato_ddg(cuerpo: str, href: str, termino: str) -> float:
```

**Qué hace**\
ANTES: se devolvía el PRIMER resultado que pasara los filtros de
calidad, en el orden en que ddgs (scraping, sin API oficial) los
entregara esa vez. Ese orden NO es estable entre una búsqueda y otra
para el mismo término, así que la respuesta cambiaba sin ningún criterio
real de cuál era mejor (ej. a veces la definición general de Lilligant,
otras veces un dato lateral sobre el aroma de su aceite esencial ---
dependía de la suerte del scraping, no de cuál fuente era más completa).
AHORA: se recolectan TODOS los candidatos que pasan los filtros duros y
se puntúan con esta heurística para elegir siempre el mismo tipo de
candidato, sin importar el orden en que haya llegado desde DDG.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `cuerpo: str`,
`href: str`, `termino: str`.

**Qué devuelve**\
`float`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `ddgs()`, `mejor()`, `findall()`,
`lower()`, `nicho()`, `any()`, `in()`, `endswith()`, `frase()`, `not()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `cuerpo: str` - `href: str` - `termino: str`

**Nota**\
ANTES: se devolvía el PRIMER resultado que pasara los filtros de
calidad, en el orden en que ddgs (scraping, sin API oficial) los
entregara esa vez. Ese orden NO es estable entre una búsqueda y otra
para el mismo término, así que la respuesta cambiaba sin ningún criterio
real de cuál era mejor (ej. a veces la definición general de Lilligant,
otras veces un dato lateral sobre el aroma de su aceite esencial ---
dependía de la suerte del scraping, no de cuál fuente era más completa).
AHORA: se recolectan TODOS los candidatos que pasan los filtros duros y
se puntúan con esta heurística para elegir siempre el mismo tipo de
candidato, sin importar el orden en que haya llegado desde DDG.

------------------------------------------------------------------------

### 226. `_recolectar_candidatos_ddg()`

**Tipo:** Función interna

**Firma**

``` python
 def _recolectar_candidatos_ddg(termino: str, max_resultados: int, sufijo_busqueda: str, permitir_no_espanol: bool) -> list:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`,
`max_resultados: int`, `sufijo_busqueda: str`,
`permitir_no_espanol: bool`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Usa bloques `with` para gestionar recursos de forma
controlada. - Normaliza texto antes de algunas comparaciones o
búsquedas.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `termino: str` - `max_resultados: int` -
`sufijo_busqueda: str` - `permitir_no_espanol: bool`

**Funciones que usa o que están relacionadas**\
`_es_boilerplate_navegacion()`.

------------------------------------------------------------------------

### 227. `_buscar_duckduckgo()`

**Tipo:** Función interna

**Firma**

``` python
 def _buscar_duckduckgo(termino: str, max_resultados: int = 5, sufijo_busqueda: str = "wiki", permitir_no_espanol: bool = False) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`,
`max_resultados: int = 5`, `sufijo_busqueda: str = "wiki"`,
`permitir_no_espanol: bool = False`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_recolectar_candidatos_ddg()`,
`sort()`, `candidato()`, `válido()`, `_limpiar_texto_extraido()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `termino: str` - `max_resultados: int = 5` -
`sufijo_busqueda: str = "wiki"` - `permitir_no_espanol: bool = False`

**Funciones que usa o que están relacionadas**\
`_recolectar_candidatos_ddg()`, `_limpiar_texto_extraido()`.

------------------------------------------------------------------------

### 228. `_buscar_online()`

**Tipo:** Función interna

**Firma**

``` python
 def _buscar_online(termino: str):
```

**Qué hace**\
Ejecuta la cascada de búsqueda en vivo (Wikipedia -\> DDG -\> DDG con
sesgo a español -\> DDG en inglés como último recurso). Devuelve una
tupla (texto_crudo, fue_fuente_no_espanola). A propósito NO trunca ni
agrega el prefijo '\[EN\]' -- eso lo hace quien llama, después de saber
si este resultado gana o pierde la comparación contra lo guardado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `termino: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `vivo()`, `tupla()`,
`_buscar_wikipedia()`, `_buscar_duckduckgo()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `termino: str`

**Funciones que usa o que están relacionadas**\
`_buscar_wikipedia()`, `_buscar_duckduckgo()`.

**Nota**\
Ejecuta la cascada de búsqueda en vivo (Wikipedia -\> DDG -\> DDG con
sesgo a español -\> DDG en inglés como último recurso). Devuelve una
tupla (texto_crudo, fue_fuente_no_espanola). A propósito NO trunca ni
agrega el prefijo '\[EN\]' -- eso lo hace quien llama, después de saber
si este resultado gana o pierde la comparación contra lo guardado.

------------------------------------------------------------------------

### 229. `_preparar_contexto()`

**Tipo:** Función interna

**Firma**

``` python
 def _preparar_contexto(contexto: str, fuente_no_espanola: bool) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `contexto: str`,
`fuente_no_espanola: bool`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `rsplit()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `contexto: str` - `fuente_no_espanola: bool`

------------------------------------------------------------------------

### 230. `_puntuar_calidad_receta()`

**Tipo:** Función interna

**Firma**

``` python
 def _puntuar_calidad_receta(estructura: dict, termino: str) -> float:
```

**Qué hace**\
Heurística de calidad para decidir si una receta estructurada nueva
(recién extraída de internet) es mejor que una ya guardada en disco para
el mismo término -- mismo espíritu que \_puntuar_calidad_texto, pero
adaptada a ingredientes/pasos en vez de texto plano. No mide qué tan
actualizada está (eso no se puede saber de un texto), solo qué tan
completa y bien formada se ve: más ingredientes/pasos, pasos con detalle
real (no solo 'Y listo!'), y relevancia frente al término.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `estructura: dict`,
`termino: str`.

**Qué devuelve**\
`float`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `nueva()`, `está()`, `real()`, `get()`,
`cortos()`, `findall()`, `lower()`, `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `estructura: dict` - `termino: str`

**Nota**\
Heurística de calidad para decidir si una receta estructurada nueva
(recién extraída de internet) es mejor que una ya guardada en disco para
el mismo término -- mismo espíritu que \_puntuar_calidad_texto, pero
adaptada a ingredientes/pasos en vez de texto plano. No mide qué tan
actualizada está (eso no se puede saber de un texto), solo qué tan
completa y bien formada se ve: más ingredientes/pasos, pasos con detalle
real (no solo 'Y listo!'), y relevancia frente al término.

------------------------------------------------------------------------

### 231. `_puntuar_calidad_texto()`

**Tipo:** Función interna

**Firma**

``` python
 def _puntuar_calidad_texto(texto: str, termino: str) -> float:
```

**Qué hace**\
Decide cuál de dos textos factuales (el guardado en disco vs. el recién
encontrado en internet) es 'mejor'. Reusa el mismo criterio que ya usas
para puntuar candidatos de DDG (longitud razonable + solapamiento de
palabras con el término), más señales pensadas específicamente para esta
comparación: - más oraciones completas = texto más desarrollado, no un
fragmento cortado a medias. IMPORTANTE: se cuenta por RACHAS de
puntuación (\[.!?\]+), no por carácter -- "etc..." cuenta como 1 fin de
oración, no como 3. Contarlo por carácter fue el bug real que hizo
perder a Lilligant: un snippet de DDG cortado a la mitad y terminado en
elipsis ("...formas, datos, etc...") sumaba +1.5 solo por los 3 puntos,
más que el texto bueno con sus 2 oraciones normales (+1.0). -
penalización si el texto TERMINA en "..." o "...": es la señal más
confiable de que es una meta-description/teaser de un agregador ("Toda
la información sobre X en todos los juegos de...") y no contenido real
-- debe restar, no sumar. - penalización fuerte si el texto quedó
marcado '\[EN\]' (fuente en inglés sin traducir): ante empate, siempre
gana el español. NO mide qué tan actualizado está el dato -- eso ninguna
heurística de texto puede saberlo, solo qué tan bien formado y relevante
se ve.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`termino: str`.

**Qué devuelve**\
`float`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `factuales()`, `DDG()`, `puntuación()`,
`elipsis()`, `normales()`, `agregador()`, `startswith()`, `strip()`,
`findall()`, `lower()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `termino: str`

**Nota**\
Decide cuál de dos textos factuales (el guardado en disco vs. el recién
encontrado en internet) es 'mejor'. Reusa el mismo criterio que ya usas
para puntuar candidatos de DDG (longitud razonable + solapamiento de
palabras con el término), más señales pensadas específicamente para esta
comparación: - más oraciones completas = texto más desarrollado, no un
fragmento cortado a medias. IMPORTANTE: se cuenta por RACHAS de
puntuación (\[.!?\]+), no por carácter -- "etc..." cuenta como 1 fin de
oración, no como 3. Contarlo por carácter fue el bug real que hizo
perder a Lilligant: un snippet de DDG cortado a la mitad y terminado en
elipsis ("...formas, datos, etc...") sumaba +1.5 solo por los 3 puntos,
más que el texto bueno con sus 2 oraciones normales (+1.0). -
penalización si el texto TERMINA en "..." o "...": es la señal más
confiable de que es una meta-description/teaser de un agregador ("Toda
la información sobre X en todos los juegos de...") y no contenido real
-- debe restar, no sumar. - penalización fuerte si el texto quedó
marcado '\[EN\]' (fuente en inglés sin traducir): ante empate, siempre
gana el español. NO mide qué tan actualizado está el dato -- eso ninguna
heurística de texto puede saberlo, solo qué tan bien formado y relevante
se ve.

------------------------------------------------------------------------

### 232. `obtener_contexto_factual()`

**Tipo:** Función

**Firma**

``` python
 def obtener_contexto_factual(consulta: str) -> str:
```

**Qué hace**\
Punto de entrada único para el resto de la app. Devuelve texto REAL
extraído de internet (o del respaldo local en disco), o calculado, o ""
si no se encontró nada. ORDEN: con internet, SIEMPRE se hace la búsqueda
en vivo y se compara contra lo guardado en data/info_aprendida.json (si
había algo); gana el que tenga mejor puntaje de calidad. Sin internet,
se usa lo guardado tal cual, sin comparar. Si el dato terminó saliendo
de una fuente en inglés (último recurso, ver más abajo), el texto
devuelto viene con el prefijo interno "\[EN\]" al principio. ia_agent.py
debe detectar ese prefijo, quitarlo antes de mostrarlo, y pedirle al
modelo que traduzca en vez de repetirlo tal cual.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `internet()`, `inglés()`,
`intentar_conversion()`, `_limpiar_termino()`,
`_termino_parece_valido()`, `_buscar_en_info_aprendida()`,
`verificar_conexion()`, `_buscar_online()`, `_preparar_contexto()`,
`_guardar_dato_aprendido()`.

**Qué modifica o toca**\
`interfaz gráfica`, `registro por consola`.

**Parámetros** - `consulta: str`

**Funciones que usa o que están relacionadas**\
`intentar_conversion()`, `_limpiar_termino()`,
`_termino_parece_valido()`, `_buscar_en_info_aprendida()`,
`verificar_conexion()`, `_buscar_online()`.

**Nota**\
Punto de entrada único para el resto de la app. Devuelve texto REAL
extraído de internet (o del respaldo local en disco), o calculado, o ""
si no se encontró nada. ORDEN: con internet, SIEMPRE se hace la búsqueda
en vivo y se compara contra lo guardado en data/info_aprendida.json (si
había algo); gana el que tenga mejor puntaje de calidad. Sin internet,
se usa lo guardado tal cual, sin comparar. Si el dato terminó saliendo
de una fuente en inglés (último recurso, ver más abajo), el texto
devuelto viene con el prefijo interno "\[EN\]" al principio. ia_agent.py
debe detectar ese prefijo, quitarlo antes de mostrarlo, y pedirle al
modelo que traduzca en vez de repetirlo tal cual.

------------------------------------------------------------------------

### 233. `_extraer_pdf()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_pdf(ruta: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `ruta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `append()`, `get_text()`, `close()`, `join()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros** - `ruta: str`

------------------------------------------------------------------------

### 234. `_extraer_docx()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_docx(ruta: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `ruta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `Document()`, `strip()`, `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `ruta: str`

------------------------------------------------------------------------

### 235. `_extraer_txt()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_txt(ruta: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `ruta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Usa bloques `with` para gestionar recursos de forma
controlada. - Apoya su trabajo en `read()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros** - `ruta: str`

------------------------------------------------------------------------

### 236. `extraer_texto_archivo()`

**Tipo:** Función

**Firma**

``` python
 def extraer_texto_archivo(ruta: str) -> str:
```

**Qué hace**\
Punto de entrada único. Devuelve el texto extraído (truncado a un tope
de seguridad) o lanza una excepción si el formato no es soportado o
falla la lectura. Diseñado para llamarse desde un hilo secundario.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `ruta: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `extraído()`, `splitext()`, `lower()`,
`_extraer_pdf()`, `_extraer_docx()`, `_extraer_txt()`, `ValueError()`,
`strip()`, `rsplit()`, `extraíble()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `ruta: str`

**Funciones que usa o que están relacionadas**\
`_extraer_pdf()`, `_extraer_docx()`, `_extraer_txt()`.

**Nota**\
Punto de entrada único. Devuelve el texto extraído (truncado a un tope
de seguridad) o lanza una excepción si el formato no es soportado o
falla la lectura. Diseñado para llamarse desde un hilo secundario.

------------------------------------------------------------------------

## 12. Rutas y datos de aplicación

**Ruta:** `utils/paths_utils.py`\
**Funciones/métodos:** 5

**Dependencias que usa este módulo:** `os`, `sys`.

### 237. `get_appdata_dir()`

**Tipo:** Función

**Firma**

``` python
 def get_appdata_dir() -> str:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `getenv()`, `expanduser()`,
`join()`, `makedirs()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 238. `carpeta_datos()`

**Tipo:** Función

**Firma**

``` python
 def carpeta_datos(*subcarpetas: str) -> str:
```

**Qué hace**\
Devuelve (y crea si hace falta) una subcarpeta dentro de la carpeta de
datos de la app (ver get_appdata_dir). Ej:
carpeta_datos('piston_packages').

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `*subcarpetas: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `Devuelve()`, `app()`, `join()`,
`get_appdata_dir()`, `makedirs()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros** - `*subcarpetas: str`

**Funciones que usa o que están relacionadas**\
`get_appdata_dir()`.

**Nota**\
Devuelve (y crea si hace falta) una subcarpeta dentro de la carpeta de
datos de la app (ver get_appdata_dir). Ej:
carpeta_datos('piston_packages').

------------------------------------------------------------------------

### 239. `ruta_recurso_empaquetado()`

**Tipo:** Función

**Firma**

``` python
 def ruta_recurso_empaquetado(*partes: str) -> str:
```

**Qué hace**\
Resuelve la ruta a un archivo que viaja EMPAQUETADO con el .exe (ej.
docker-compose.yml), no uno que se genera en runtime. Con PyInstaller,
esos archivos se desempaquetan en una carpeta temporal accesible via
sys.\_MEIPASS -- NO junto al .exe ni en el directorio de trabajo actual,
que es el error típico ('me funciona en desarrollo pero el .exe no
encuentra el archivo').

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `*partes: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `exe()`, `típico()`,
`abspath()`, `join()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros** - `*partes: str`

**Nota**\
Resuelve la ruta a un archivo que viaja EMPAQUETADO con el .exe (ej.
docker-compose.yml), no uno que se genera en runtime. Con PyInstaller,
esos archivos se desempaquetan en una carpeta temporal accesible via
sys.\_MEIPASS -- NO junto al .exe ni en el directorio de trabajo actual,
que es el error típico ('me funciona en desarrollo pero el .exe no
encuentra el archivo').

------------------------------------------------------------------------

### 240. `aviso_docker_ya_visto()`

**Tipo:** Función

**Firma**

``` python
 def aviso_docker_ya_visto() -> bool:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Apoya su trabajo en `join()`, `get_appdata_dir()`,
`exists()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`get_appdata_dir()`.

------------------------------------------------------------------------

### 241. `marcar_aviso_docker_visto()`

**Tipo:** Función

**Firma**

``` python
 def marcar_aviso_docker_visto() -> None:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Usa bloques `with`
para gestionar recursos de forma controlada. - Apoya su trabajo en
`join()`, `get_appdata_dir()`, `write()`.

**Qué modifica o toca**\
`archivos/carpetas`, `procesos externos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`get_appdata_dir()`.

------------------------------------------------------------------------

## 13. Herramientas del sistema y datos externos

**Ruta:** `utils/system_tools.py`\
**Funciones/métodos:** 14

**Dependencias que usa este módulo:** `gc`, `os`, `re`, `shutil`,
`subprocess`, `time`, `webbrowser`, `requests`, `langchain.tools`,
`model.config_manager`.

### 242. `abrir_programa()`

**Tipo:** Función

**Firma**

``` python
def abrir_programa(nombre: str) -> str:
```

**Qué hace**\
Abre un programa por su alias.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en
`cargar_configuracion()`, `get()`, `lower()`, `exists()`, `Popen()`,
`BATERÍA()`.

**Qué modifica o toca**\
`archivos/carpetas`, `procesos externos`.

**Parámetros** - `nombre: str`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`.

------------------------------------------------------------------------

### 243. `leer_bateria()`

**Tipo:** Función

**Firma**

``` python
def leer_bateria() -> str:
```

**Qué hace**\
Lee un dato del sistema o de una fuente externa.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`sensors_battery()`, `batería()`, `PROCESO()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 244. `elevar_prioridad_ollama()`

**Tipo:** Función

**Firma**

``` python
def elevar_prioridad_ollama(intentos: int = 5, espera_segundos: float = 1.0) -> str:
```

**Qué hace**\
Debe llamarse DESPUÉS de que el modelo ya esté cargado. Reintenta porque
el proceso 'runner' de Ollama puede tardar en aparecer. Reporta por
separado 'encontrado' vs 'modificado con éxito' -- antes esta función
confundía 'no tengo permiso para cambiarle la prioridad' con 'el proceso
no existe', lo cual ocultaba el problema real.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `intentos: int = 5`,
`espera_segundos: float = 1.0`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `process_iter()`, `get()`, `lower()`,
`nice()`, `type()`, `proceso()`, `Ollama()`, `return()`, `sleep()`,
`GEOLOCALIZACIÓN()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `intentos: int = 5` - `espera_segundos: float = 1.0`

**Nota**\
Debe llamarse DESPUÉS de que el modelo ya esté cargado. Reintenta porque
el proceso 'runner' de Ollama puede tardar en aparecer. Reporta por
separado 'encontrado' vs 'modificado con éxito' -- antes esta función
confundía 'no tengo permiso para cambiarle la prioridad' con 'el proceso
no existe', lo cual ocultaba el problema real.

------------------------------------------------------------------------

### 245. `_resolver_ubicacion_por_ip()`

**Tipo:** Función interna

**Firma**

``` python
def _resolver_ubicacion_por_ip() -> dict | None:
```

**Qué hace**\
Pega a ip-api.com (gratis, sin API key) para resolver la ubicación
aproximada por IP pública. Devuelve None si falla (sin internet, etc).
Nota: es precisión a nivel ciudad, no exacta al metro -- si más adelante
quieres más exactitud, la opción es la API de Geolocalización de Windows
(usa WiFi/GPS), pero requiere el paquete 'winsdk' y permiso del usuario;
esto de aquí es la opción ligera y sin dependencias.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`dict | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`com()`, `falla()`, `Windows()`, `get()`, `type()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros**\
Ninguno.

**Nota**\
Pega a ip-api.com (gratis, sin API key) para resolver la ubicación
aproximada por IP pública. Devuelve None si falla (sin internet, etc).
Nota: es precisión a nivel ciudad, no exacta al metro -- si más adelante
quieres más exactitud, la opción es la API de Geolocalización de Windows
(usa WiFi/GPS), pero requiere el paquete 'winsdk' y permiso del usuario;
esto de aquí es la opción ligera y sin dependencias.

------------------------------------------------------------------------

### 246. `obtener_ubicacion_actual()`

**Tipo:** Función

**Firma**

``` python
 def obtener_ubicacion_actual() -> dict | None:
```

**Qué hace**\
Ubicación cacheada. CRÍTICO: cachea tanto éxito como fallo. Si el valor
cambiara entre la construcción del prefijo del warmup y la del primer
mensaje real, el system prompt dejaría de coincidir token por token y
Ollama reprocesaría TODO el prompt desde cero -- exactamente el mismo
problema documentado arriba para num_ctx, pero causado por contenido en
vez de por opciones.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`dict | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `and()`, `_resolver_ubicacion_por_ip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_resolver_ubicacion_por_ip()`.

**Nota**\
Ubicación cacheada. CRÍTICO: cachea tanto éxito como fallo. Si el valor
cambiara entre la construcción del prefijo del warmup y la del primer
mensaje real, el system prompt dejaría de coincidir token por token y
Ollama reprocesaría TODO el prompt desde cero -- exactamente el mismo
problema documentado arriba para num_ctx, pero causado por contenido en
vez de por opciones.

------------------------------------------------------------------------

### 247. `leer_ubicacion()`

**Tipo:** Función

**Firma**

``` python
 def leer_ubicacion() -> str:
```

**Qué hace**\
Respuesta instantánea de 'dónde estamos', bypass total del LLM.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `obtener_ubicacion_actual()`, `get()`,
`actual()`, `in()`, `join()`, `ABSOLUTO()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`obtener_ubicacion_actual()`.

**Nota**\
Respuesta instantánea de 'dónde estamos', bypass total del LLM.

------------------------------------------------------------------------

### 248. `_obtener_endpoint_volumen()`

**Tipo:** Función interna

**Firma**

``` python
def _obtener_endpoint_volumen():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `nuevo()`, `CoInitialize()`,
`GetSpeakers()`, `in()`, `RuntimeError()`, `incompatible()`, `type()`,
`Activate()`, `cast()`, `POINTER()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 249. `_set_mute()`

**Tipo:** Función interna

**Firma**

``` python
 def _set_mute(valor: bool) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `valor: bool`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_obtener_endpoint_volumen()`, `SetMute()`, `collect()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `valor: bool`

**Funciones que usa o que están relacionadas**\
`_obtener_endpoint_volumen()`.

------------------------------------------------------------------------

### 250. `_set_volumen_absoluto()`

**Tipo:** Función interna

**Firma**

``` python
 def _set_volumen_absoluto(nivel: float) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nivel: float`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_obtener_endpoint_volumen()`, `SetMasterVolumeLevelScalar()`, `type()`,
`collect()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `nivel: float`

**Funciones que usa o que están relacionadas**\
`_obtener_endpoint_volumen()`.

------------------------------------------------------------------------

### 251. `_obtener_volumen_actual()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_volumen_actual() -> float | None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`float | None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_obtener_endpoint_volumen()`, `GetMasterVolumeLevelScalar()`, `type()`,
`collect()`, `CLIMA()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_obtener_endpoint_volumen()`.

------------------------------------------------------------------------

### 252. `_describir_codigo_clima()`

**Tipo:** Función interna

**Firma**

``` python
 def _describir_codigo_clima(codigo) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `codigo`

------------------------------------------------------------------------

### 253. `obtener_clima_actual()`

**Tipo:** Función

**Firma**

``` python
 def obtener_clima_actual() -> str:
```

**Qué hace**\
Clima 100% dinámico: usa la ubicación real resuelta por IP, no
coordenadas hardcodeadas. Funciona igual para alguien en Torreón que
para alguien en Chicago.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`obtener_ubicacion_actual()`, `get()`, `_describir_codigo_clima()`,
`return()`, `type()`.

**Qué modifica o toca**\
`red o recursos externos`, `registro por consola`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`obtener_ubicacion_actual()`, `_describir_codigo_clima()`.

**Nota**\
Clima 100% dinámico: usa la ubicación real resuelta por IP, no
coordenadas hardcodeadas. Funciona igual para alguien en Torreón que
para alguien en Chicago.

------------------------------------------------------------------------

### 254. `ejecutar_comando_os()`

**Tipo:** Función

**Firma**

``` python
 def ejecutar_comando_os(accion: str, params: str, mensaje_original: str = "") -> str:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `accion: str`,
`params: str`, `mensaje_original: str = ""`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Protege parte del estado compartido frente a
accesos simultáneos. - Aprovecha o actualiza una caché para evitar
trabajo repetido.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`, `red o recursos externos`,
`registro por consola`.

**Parámetros** - `accion: str` - `params: str` -
`mensaje_original: str = ""`

**Funciones que usa o que están relacionadas**\
`cargar_configuracion()`.

------------------------------------------------------------------------

### 255. `_cumple_condicion()`

**Tipo:** Función interna

**Firma**

``` python
 def _cumple_condicion(archivo: dict, regla: dict) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `archivo: dict`,
`regla: dict`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `lower()`, `strip()`, `any()`,
`in()`, `now()`, `strptime()`, `join()`, `isfile()`, `sub()`.

**Qué modifica o toca**\
`archivos/carpetas`, `JSON`, `red o recursos externos`,
`registro por consola`.

**Parámetros** - `archivo: dict` - `regla: dict`

------------------------------------------------------------------------

## 14. Pestaña de chat

**Ruta:** `view/tabs/chat_tab.py`\
**Funciones/métodos:** 80

**Dependencias que usa este módulo:** `os`, `threading`, `datetime`,
`re`, `customtkinter as ctk`, `tkinter`, `PIL`,
`services.voice.voice_output`, `utils.file_reader`, `services.ai_agent`,
`services.background_monitor`, `services.image_vision`,
`services.context_injector`, `services.file_search_engine`.

### 256. `_autodetectar_lenguaje()`

**Tipo:** Función interna

**Firma**

``` python
 def _autodetectar_lenguaje(self, codigo: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `search()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `codigo: str`

------------------------------------------------------------------------

### 257. `__init__()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def __init__(self, master, config: dict):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `Zerai()`, `usuario()`,
`_construir_widgets()`, `_desbloquear_ui()`, `configure()`,
`_set_estado_modelo()`, `SystemMonitor()`, `aquí()`,
`_precalentar_ubicacion()`, `Thread()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `master` - `config: dict`

**Funciones que usa o que están relacionadas**\
`_construir_widgets()`, `_desbloquear_ui()`, `_set_estado_modelo()`,
`_precalentar_ubicacion()`.

------------------------------------------------------------------------

### 258. `_autodetectar_lenguaje()`

**Tipo:** Función interna

**Firma**

``` python
 def _autodetectar_lenguaje(self, codigo: str) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `search()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `codigo: str`

------------------------------------------------------------------------

### 259. `_abrir_reparacion_rapida()`

**Tipo:** Función interna

**Firma**

``` python
 def _abrir_reparacion_rapida(self, codigo_copiado: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo_copiado: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_autodetectar_lenguaje()`,
`CTkToplevel()`, `title()`, `geometry()`, `minsize()`, `transient()`,
`winfo_toplevel()`, `grab_set()`, `CTkLabel()`, `CTkFont()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `codigo_copiado: str`

**Funciones que usa o que están relacionadas**\
`_autodetectar_lenguaje()`.

------------------------------------------------------------------------

### 260. `hilo_diagnostico()`

**Tipo:** Función

**Firma**

``` python
 def hilo_diagnostico():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en `get()`,
`verificar_codigo()`, `strip()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`verificar_codigo()`.

------------------------------------------------------------------------

### 261. `actualizar()`

**Tipo:** Función

**Firma**

``` python
 def actualizar():
```

**Qué hace**\
Actualiza el estado visual o interno de un componente.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `delete()`, `insert()`,
`after()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`start()`.

------------------------------------------------------------------------

### 262. `ensamblar_y_enviar()`

**Tipo:** Función

**Firma**

``` python
 def ensamblar_y_enviar():
```

**Qué hace**\
Evita que la ventana arranque tan angosta que el chat quede cortado --
antes había que estirarla manualmente para ver todo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Normaliza texto antes
de algunas comparaciones o búsquedas. - Apoya su trabajo en `get()`,
`strip()`, `destroy()`, `select()`, `_agregar_burbuja()`,
`_bloquear_ui()`, `Thread()`, `start()`, `CTkButton()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_agregar_burbuja()`, `_bloquear_ui()`, `start()`.

**Nota**\
Evita que la ventana arranque tan angosta que el chat quede cortado --
antes había que estirarla manualmente para ver todo.

------------------------------------------------------------------------

### 263. `_construir_widgets()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _construir_widgets(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `CTkFrame()`, `pack()`,
`CTkButton()`, `CTkLabel()`, `CTkFont()`, `CTkScrollableFrame()`,
`grid_columnconfigure()`, `grid()`, `CTkCheckBox()`, `CTkEntry()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 264. `_fijar_tamano_minimo_ventana()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _fijar_tamano_minimo_ventana(self):
```

**Qué hace**\
Evita que la ventana arranque tan angosta que el chat quede cortado --
antes había que estirarla manualmente para ver todo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`winfo_toplevel()`, `minsize()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Nota**\
Evita que la ventana arranque tan angosta que el chat quede cortado --
antes había que estirarla manualmente para ver todo.

------------------------------------------------------------------------

### 265. `_precalentar_ubicacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _precalentar_ubicacion(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`obtener_ubicacion_actual()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`obtener_ubicacion_actual()`.

------------------------------------------------------------------------

### 266. `_hilo_preparar_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_preparar_voz(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en
`asegurar_piper_y_voz_default()`, `after()`, `_mostrar_toast()`.

**Qué modifica o toca**\
`hilos/eventos`, `reproducción/síntesis de voz`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`asegurar_piper_y_voz_default()`, `_mostrar_toast()`.

------------------------------------------------------------------------

### 267. `_calcular_wraplength()`

**Tipo:** Función interna

**Firma**

``` python
 def _calcular_wraplength(self) -> int:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`int`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `winfo_width()`, `renderizado()`,
`winfo_toplevel()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 268. `_on_chat_resize()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_chat_resize(self, event=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `after_cancel()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `event=None`

------------------------------------------------------------------------

### 269. `_reajustar_burbujas()`

**Tipo:** Función interna

**Firma**

``` python
 def _reajustar_burbujas(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Controla errores con `try/except` en lugar de dejar que todos los fallos
lleguen al nivel superior. - Apoya su trabajo en
`_calcular_wraplength()`, `configure()`, `HERRAMIENTAS()`,
`_abrir_menu_codigo()`, `CTkToplevel()`, `title()`, `geometry()`,
`minsize()`, `transient()`, `winfo_toplevel()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_calcular_wraplength()`, `_abrir_menu_codigo()`.

------------------------------------------------------------------------

### 270. `_abrir_menu_codigo()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _abrir_menu_codigo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `CTkToplevel()`, `title()`,
`geometry()`, `minsize()`, `transient()`, `winfo_toplevel()`,
`grab_set()`, `CTkLabel()`, `CTkFont()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 271. `ensamblar_y_enviar()`

**Tipo:** Función

**Firma**

``` python
 def ensamblar_y_enviar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`, `destroy()`,
`select()`, `_agregar_burbuja()`, `_bloquear_ui()`, `Thread()`,
`start()`, `CTkButton()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_agregar_burbuja()`, `_bloquear_ui()`, `start()`.

------------------------------------------------------------------------

### 272. `_abrir_menu_imagen()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _abrir_menu_imagen(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `CTkToplevel()`, `title()`,
`geometry()`, `minsize()`, `transient()`, `winfo_toplevel()`,
`grab_set()`, `CTkLabel()`, `Mensaje()`, `CTkFont()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 273. `elegir_archivo()`

**Tipo:** Función

**Firma**

``` python
 def elegir_archivo():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`askopenfilename()`, `thumbnail()`, `CTkImage()`, `configure()`,
`replace()`, `split()`, `CTkButton()`, `pack()`.

**Qué modifica o toca**\
`archivos/carpetas`, `interfaz gráfica`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 274. `ensamblar_y_enviar()`

**Tipo:** Función

**Firma**

``` python
 def ensamblar_y_enviar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`, `destroy()`,
`_agregar_burbuja()`, `_bloquear_ui()`, `_set_estado_modelo()`,
`configure()`, `imagen()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_agregar_burbuja()`, `_bloquear_ui()`, `_set_estado_modelo()`,
`start()`.

------------------------------------------------------------------------

### 275. `_hilo_procesar_imagen()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_procesar_imagen(self, ruta: str, instruccion: str):
```

**Qué hace**\
Ejecuta la generación de descripción visual en segundo plano para no
congelar Tkinter.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `ruta: str`,
`instruccion: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en
`generar_descripcion_visual()`, `after()`, `configure()`, `strip()`,
`startswith()`, `_set_estado_modelo()`, `_obtener_respuesta()`,
`_abrir_menu_buscador_archivos()`, `get()`, `expanduser()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros** - `ruta: str` - `instruccion: str`

**Funciones que usa o que están relacionadas**\
`_set_estado_modelo()`, `_obtener_respuesta()`,
`_abrir_menu_buscador_archivos()`.

**Nota**\
Ejecuta la generación de descripción visual en segundo plano para no
congelar Tkinter

------------------------------------------------------------------------

### 276. `_abrir_menu_buscador_archivos()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _abrir_menu_buscador_archivos(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `get()`, `expanduser()`,
`FileIndexer()`, `CTkToplevel()`, `title()`, `geometry()`, `minsize()`,
`transient()`, `winfo_toplevel()`, `grab_set()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 277. `elegir_carpeta()`

**Tipo:** Función

**Firma**

``` python
 def elegir_carpeta():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `askdirectory()`, `configure()`, `CTkButton()`, `pack()`,
`reindexar()`, `Style()`, `theme_use()`, `map()`, `CTkFrame()`,
`Treeview()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`reindexar()`.

------------------------------------------------------------------------

### 278. `_hijos_ordenados()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _hijos_ordenados(carpeta: str) -> list:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `carpeta: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `normpath()`, `get()`, `append()`, `basename()`,
`archivo()`, `sort()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `carpeta: str`

------------------------------------------------------------------------

### 279. `_insertar_nodo()`

**Tipo:** Función interna

**Firma**

``` python
 def _insertar_nodo(parent_iid: str, carpeta: str, tipo: str, nombre: str, tam: int, detalle: str, ruta_real: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `parent_iid: str`,
`carpeta: str`, `tipo: str`, `nombre: str`, `tam: int`, `detalle: str`,
`ruta_real: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `insert()`, `formatear_tamano()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `parent_iid: str` - `carpeta: str` - `tipo: str` -
`nombre: str` - `tam: int` - `detalle: str` - `ruta_real: str`

**Funciones que usa o que están relacionadas**\
`formatear_tamano()`.

------------------------------------------------------------------------

### 280. `poblar_arbol_raiz()`

**Tipo:** Función

**Firma**

``` python
 def poblar_arbol_raiz():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `delete()`, `get_children()`, `clear()`,
`_hijos_ordenados()`, `_insertar_nodo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_hijos_ordenados()`, `_insertar_nodo()`.

------------------------------------------------------------------------

### 281. `expandir_nodo()`

**Tipo:** Función

**Firma**

``` python
 def expandir_nodo(_evento=None):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_evento=None`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `focus()`, `get_children()`, `delete()`,
`_hijos_ordenados()`, `_insertar_nodo()`, `add()`, `bind()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `_evento=None`

**Funciones que usa o que están relacionadas**\
`_hijos_ordenados()`, `_insertar_nodo()`.

------------------------------------------------------------------------

### 282. `doble_clic()`

**Tipo:** Función

**Firma**

``` python
 def doble_clic(_evento=None):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_evento=None`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`focus()`, `item()`, `startfile()`, `dirname()`, `bind()`,
`abrir_en_explorador()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `_evento=None`

**Funciones que usa o que están relacionadas**\
`abrir_en_explorador()`.

------------------------------------------------------------------------

### 283. `abrir_en_explorador()`

**Tipo:** Método · **Clase:** `ChatTab`

**Firma**

``` python
def abrir_en_explorador(ruta: str):
```

**Qué hace**\
Abre o lanza el recurso indicado.

**Cómo se usa**\
Se llama sobre una instancia y recibe `ruta: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`startfile()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `ruta: str`

------------------------------------------------------------------------

### 284. `mostrar_menu_contextual()`

**Tipo:** Función

**Firma**

``` python
 def mostrar_menu_contextual(evento):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `evento`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `identify_row()`, `selection_set()`,
`focus()`, `item()`, `dirname()`, `Menu()`, `add_command()`,
`abrir_en_explorador()`, `_copiar_texto()`, `tk_popup()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `evento`

**Funciones que usa o que están relacionadas**\
`abrir_en_explorador()`, `_copiar_texto()`.

------------------------------------------------------------------------

### 285. `_animar_spinner()`

**Tipo:** Función interna

**Firma**

``` python
 def _animar_spinner():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 286. `mostrar_carga()`

**Tipo:** Función

**Firma**

``` python
 def mostrar_carga(texto: str = "Cargando..."):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`texto: str = "Cargando..."`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `place()`, `lift()`,
`_animar_spinner()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str = "Cargando..."`

**Funciones que usa o que están relacionadas**\
`_animar_spinner()`.

------------------------------------------------------------------------

### 287. `ocultar_carga()`

**Tipo:** Función

**Firma**

``` python
 def ocultar_carga():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `after_cancel()`, `place_forget()`,
`estructura()`, `iniciar_calculo_estructura()`, `mostrar_carga()`,
`configure()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`iniciar_calculo_estructura()`, `mostrar_carga()`, `start()`.

------------------------------------------------------------------------

### 288. `iniciar_calculo_estructura()`

**Tipo:** Método · **Clase:** `ChatTab`

**Firma**

``` python
def iniciar_calculo_estructura(mensaje: str = "Calculando pesos de carpetas..."):
```

**Qué hace**\
Inicia un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
Se llama sobre una instancia y recibe
`mensaje: str = "Calculando pesos de carpetas..."`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `mostrar_carga()`,
`configure()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `mensaje: str = "Calculando pesos de carpetas..."`

**Funciones que usa o que están relacionadas**\
`mostrar_carga()`, `start()`.

------------------------------------------------------------------------

### 289. `hilo_calcular_estructura()`

**Tipo:** Función

**Firma**

``` python
 def hilo_calcular_estructura():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `ventana()`, `grande()`,
`calcular_estructura_carpetas()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`calcular_estructura_carpetas()`.

------------------------------------------------------------------------

### 290. `terminar()`

**Tipo:** Función

**Firma**

``` python
 def terminar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `poblar_arbol_raiz()`,
`ocultar_carga()`, `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`poblar_arbol_raiz()`, `ocultar_carga()`.

------------------------------------------------------------------------

### 291. `reindexar()`

**Tipo:** Función

**Firma**

``` python
 def reindexar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `mostrar_carga()`,
`configure()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`mostrar_carga()`, `start()`.

------------------------------------------------------------------------

### 292. `hilo_reindexar()`

**Tipo:** Función

**Firma**

``` python
 def hilo_reindexar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `reindexar()`, `after()`,
`configure()`, `iniciar_calculo_estructura()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`reindexar()`, `iniciar_calculo_estructura()`.

------------------------------------------------------------------------

### 293. `iniciar_carga_inicial()`

**Tipo:** Función

**Firma**

``` python
 def iniciar_carga_inicial():
```

**Qué hace**\
Inicia un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `mostrar_carga()`, `Thread()`,
`start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`mostrar_carga()`, `start()`.

------------------------------------------------------------------------

### 294. `hilo_carga_inicial()`

**Tipo:** Función

**Firma**

``` python
 def hilo_carga_inicial():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `cargar_cache()`, `after()`,
`configure()`, `archivos()`, `iniciar_calculo_estructura()`,
`iniciar_carga_inicial()`, `CTkFrame()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`cargar_cache()`, `iniciar_calculo_estructura()`,
`iniciar_carga_inicial()`.

------------------------------------------------------------------------

### 295. `poblar_resultados_planos()`

**Tipo:** Función

**Firma**

``` python
 def poblar_resultados_planos(lista: list, limite: int = 200):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `lista: list`,
`limite: int = 200`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `delete()`, `get_children()`, `clear()`, `insert()`,
`formatear_tamano()`, `fromtimestamp()`, `strftime()`, `CTkFrame()`,
`pack()`, `CTkEntry()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `lista: list` - `limite: int = 200`

**Funciones que usa o que están relacionadas**\
`formatear_tamano()`.

------------------------------------------------------------------------

### 296. `filtrar_rapido()`

**Tipo:** Función

**Firma**

``` python
 def filtrar_rapido(_evento=None):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_evento=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`,
`poblar_resultados_planos()`, `buscar_por_nombre()`,
`poblar_arbol_raiz()`, `bind()`, `CTkButton()`, `pack()`, `CTkFrame()`,
`CTkEntry()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `_evento=None`

**Funciones que usa o que están relacionadas**\
`poblar_resultados_planos()`, `buscar_por_nombre()`,
`poblar_arbol_raiz()`.

------------------------------------------------------------------------

### 297. `buscar_con_ia()`

**Tipo:** Función

**Firma**

``` python
 def buscar_con_ia():
```

**Qué hace**\
Busca información dentro de la fuente disponible.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`, `configure()`,
`Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`start()`.

------------------------------------------------------------------------

### 298. `hilo_buscar_ia()`

**Tipo:** Función

**Firma**

``` python
 def hilo_buscar_ia(consulta: str, modelo: str):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `consulta: str`,
`modelo: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`interpretar_consulta()`, `get()`, `after()`, `configure()`,
`ejecutar_filtro()`, `sort()`, `poblar_resultados_planos()`,
`resultado()`, `CTkButton()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`, `registro por consola`.

**Parámetros** - `consulta: str` - `modelo: str`

**Funciones que usa o que están relacionadas**\
`interpretar_consulta()`, `ejecutar_filtro()`,
`poblar_resultados_planos()`.

------------------------------------------------------------------------

### 300. `_extraer_bloque_codigo()`

**Tipo:** Función interna

**Firma**

``` python
 def _extraer_bloque_codigo(self, texto: str):
```

**Qué hace**\
Busca el PRIMER bloque de código markdown en texto.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `search()`, `group()`, `strip()`,
`start()`, `end()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`start()`.

**Nota**\
Busca el PRIMER bloque de código markdown en texto.

------------------------------------------------------------------------

### 301. `_obtener_codigo_original_para_diff()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_codigo_original_para_diff(self) -> str:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`str`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_extraer_bloque_codigo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_extraer_bloque_codigo()`.

------------------------------------------------------------------------

### 302. `_pintar_diff()`

**Tipo:** Función interna

**Firma**

``` python
 def _pintar_diff(self, txt_diff: ctk.CTkTextbox, codigo_viejo: str, codigo_nuevo: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando
`txt_diff: ctk.CTkTextbox`, `codigo_viejo: str`, `codigo_nuevo: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `splitlines()`, `ndiff()`, `tag_config()`, `configure()`,
`delete()`, `insert()`, `index()`, `split()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `txt_diff: ctk.CTkTextbox` - `codigo_viejo: str` -
`codigo_nuevo: str`

------------------------------------------------------------------------

### 303. `_agregar_burbuja()`

**Tipo:** Función interna

**Firma**

``` python
 def _agregar_burbuja(self, autor: str, texto: str, tipo: str = "ia"):
```

**Qué hace**\
tipo: 'usuario' \| 'ia' \| 'sistema'.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `autor: str`,
`texto: str`, `tipo: str = "ia"`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `now()`, `strftime()`, `append()`,
`CTkFrame()`, `pack()`, `CTkLabel()`, `CTkFont()`, `_auto_scroll()`,
`else()`, `upper()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `autor: str` - `texto: str` - `tipo: str = "ia"`

**Funciones que usa o que están relacionadas**\
`_auto_scroll()`.

------------------------------------------------------------------------

### 304. `_auto_scroll()`

**Tipo:** Función interna

**Firma**

``` python
 def _auto_scroll(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `update_idletasks()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

------------------------------------------------------------------------

### 305. `_hacer_scroll_abajo()`

**Tipo:** Función interna

**Firma**

``` python
 def _hacer_scroll_abajo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`yview_moveto()`, `_repetir_en_voz_alta()`, `hablar()`, `get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_repetir_en_voz_alta()`, `hablar()`.

------------------------------------------------------------------------

### 306. `_repetir_en_voz_alta()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _repetir_en_voz_alta(self, item: dict):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `item: dict`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `hablar()`, `get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `item: dict`

**Funciones que usa o que están relacionadas**\
`hablar()`.

------------------------------------------------------------------------

### 307. `_iniciar_edicion_burbuja()`

**Tipo:** Función interna

**Firma**

``` python
 def _iniciar_edicion_burbuja(self, item: dict):
```

**Qué hace**\
Reemplaza temporalmente el texto de una burbuja de Zerai por un cuadro
editable, para que el usuario corrija a mano errores de la respuesta sin
tener que regenerarla por completo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `item: dict`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `pack_forget()`,
`CTkTextbox()`, `pack()`, `insert()`, `focus_set()`, `CTkFrame()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `item: dict`

**Nota**\
Reemplaza temporalmente el texto de una burbuja de Zerai por un cuadro
editable, para que el usuario corrija a mano errores de la respuesta sin
tener que regenerarla por completo.

------------------------------------------------------------------------

### 308. `guardar()`

**Tipo:** Función

**Firma**

``` python
 def guardar():
```

**Qué hace**\
Guarda información de forma persistente.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`,
`_aplicar_edicion_burbuja()`, `destroy()`, `pack()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_aplicar_edicion_burbuja()`.

------------------------------------------------------------------------

### 309. `cancelar()`

**Tipo:** Función

**Firma**

``` python
 def cancelar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `destroy()`, `pack()`,
`CTkButton()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 310. `_aplicar_edicion_burbuja()`

**Tipo:** Función interna

**Firma**

``` python
 def _aplicar_edicion_burbuja(self, item: dict, nuevo_texto: str):
```

**Qué hace**\
Actualiza la burbuja/transcripción en pantalla y, si esta era la ÚLTIMA
respuesta de Zerai en la conversación, también corrige el historial
interno que usa el modelo (para que el contexto de los próximos turnos
sea consistente con lo que el usuario aprobó).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `item: dict`,
`nuevo_texto: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`modelo()`, `configure()`, `split()`, `strip()`, `now()`, `strftime()`,
`editar_ultimo_mensaje_ia()`, `_mostrar_toast()`,
`_regenerar_ultima_respuesta()`, `cget()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `item: dict` - `nuevo_texto: str`

**Funciones que usa o que están relacionadas**\
`editar_ultimo_mensaje_ia()`, `_mostrar_toast()`,
`_regenerar_ultima_respuesta()`.

**Nota**\
Actualiza la burbuja/transcripción en pantalla y, si esta era la ÚLTIMA
respuesta de Zerai en la conversación, también corrige el historial
interno que usa el modelo (para que el contexto de los próximos turnos
sea consistente con lo que el usuario aprobó).

------------------------------------------------------------------------

### 311. `_regenerar_ultima_respuesta()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _regenerar_ultima_respuesta(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`cget()`, `_mostrar_toast()`, `destroy()`, `remove()`,
`deshacer_ultimo_turno()`, `_agregar_burbuja()`, `_bloquear_ui()`,
`Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_mostrar_toast()`, `deshacer_ultimo_turno()`, `_agregar_burbuja()`,
`_bloquear_ui()`, `start()`.

------------------------------------------------------------------------

### 312. `_copiar_texto()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _copiar_texto(self, texto: str, mensaje_toast: str = "Copiado"):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `texto: str`,
`mensaje_toast: str = "Copiado"`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `clipboard_clear()`,
`clipboard_append()`, `update()`, `_mostrar_toast()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str` - `mensaje_toast: str = "Copiado"`

**Funciones que usa o que están relacionadas**\
`_mostrar_toast()`.

------------------------------------------------------------------------

### 313. `_copiar_chat_completo()`

**Tipo:** Función interna

**Firma**

``` python
 def _copiar_chat_completo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_mostrar_toast()`, `join()`,
`_copiar_texto()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_mostrar_toast()`, `_copiar_texto()`.

------------------------------------------------------------------------

### 314. `_mostrar_toast()`

**Tipo:** Función interna

**Firma**

``` python
 def _mostrar_toast(self, texto: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`, `after()`,
`_set_estado_modelo()`, `get()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`_set_estado_modelo()`.

------------------------------------------------------------------------

### 315. `_set_estado_modelo()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _set_estado_modelo(self, estado: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `estado: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `get()`, `configure()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `estado: str`

------------------------------------------------------------------------

### 316. `_apagar_modelo()`

**Tipo:** Función interna

**Firma**

``` python
 def _apagar_modelo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_bloquear_ui()`,
`_set_estado_modelo()`, `_agregar_burbuja()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_bloquear_ui()`, `_set_estado_modelo()`, `_agregar_burbuja()`,
`start()`.

------------------------------------------------------------------------

### 317. `_liberar_ram_manual()`

**Tipo:** Función interna

**Firma**

``` python
 def _liberar_ram_manual(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`,
`_agregar_burbuja()`, `_set_estado_modelo()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_agregar_burbuja()`, `_set_estado_modelo()`, `start()`.

------------------------------------------------------------------------

### 318. `_alternar_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _alternar_voz(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `detener_habla()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`detener_habla()`.

------------------------------------------------------------------------

### 319. `_hilo_liberar_ram()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_liberar_ram(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `liberar_vram()`, `modelo()`,
`after()`, `_agregar_burbuja()`, `configure()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`liberar_vram()`, `_agregar_burbuja()`.

------------------------------------------------------------------------

### 320. `_despertar_modelo()`

**Tipo:** Función interna

**Firma**

``` python
 def _despertar_modelo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_set_estado_modelo()`,
`_agregar_burbuja()`, `modelo()`, `configure()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_set_estado_modelo()`, `_agregar_burbuja()`, `start()`.

------------------------------------------------------------------------

### 321. `_hilo_despertar()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_despertar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `precargar_modelo_chat()`, `after()`,
`_agregar_burbuja()`, `_bloquear_ui()`, `_set_estado_modelo()`,
`Thread()`, `elevar_prioridad_ollama()`, `start()`, `configure()`.

**Qué modifica o toca**\
`hilos/eventos`, `registro por consola`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`precargar_modelo_chat()`, `_agregar_burbuja()`, `_bloquear_ui()`,
`_set_estado_modelo()`, `elevar_prioridad_ollama()`, `start()`.

------------------------------------------------------------------------

### 322. `_detener_generacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _detener_generacion(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `Thread()`, `start()`,
`_agregar_burbuja()`, `_set_estado_modelo()`, `_desbloquear_ui()`,
`_volver_a_modo_escritura()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`start()`, `_agregar_burbuja()`, `_set_estado_modelo()`,
`_desbloquear_ui()`, `_volver_a_modo_escritura()`.

------------------------------------------------------------------------

### 323. `_bloquear_ui()`

**Tipo:** Función interna

**Firma**

``` python
 def _bloquear_ui(self, procesando=True):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `procesando=True`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `_set_estado_modelo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `procesando=True`

**Funciones que usa o que están relacionadas**\
`_set_estado_modelo()`.

------------------------------------------------------------------------

### 324. `_desbloquear_ui()`

**Tipo:** Función interna

**Firma**

``` python
 def _desbloquear_ui(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `cget()`,
`_set_estado_modelo()`, `LIGERO()`, `_adjuntar_archivo()`,
`askopenfilename()`, `basename()`, `grid()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_set_estado_modelo()`, `_adjuntar_archivo()`.

------------------------------------------------------------------------

### 325. `_adjuntar_archivo()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _adjuntar_archivo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `askopenfilename()`, `basename()`,
`configure()`, `grid()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 326. `_quitar_archivo()`

**Tipo:** Función interna

**Firma**

``` python
 def _quitar_archivo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `configure()`, `grid_forget()`, `_nuevo_chat()`,
`reiniciar_memoria()`, `winfo_children()`, `destroy()`, `clear()`,
`_agregar_burbuja()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_nuevo_chat()`, `reiniciar_memoria()`, `_agregar_burbuja()`.

------------------------------------------------------------------------

### 327. `_nuevo_chat()`

**Tipo:** Método interno · **Clase:** `ChatTab`

**Firma**

``` python
def _nuevo_chat(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `reiniciar_memoria()`, `winfo_children()`,
`destroy()`, `clear()`, `_agregar_burbuja()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`reiniciar_memoria()`, `_agregar_burbuja()`.

------------------------------------------------------------------------

### 328. `solicitar_confirmacion_voz()`

**Tipo:** Función

**Firma**

``` python
 def solicitar_confirmacion_voz(self, resultado: dict):
```

**Qué hace**\
Muestra un cuadro para confirmar o corregir una palabra que el micrófono
no transcribió con suficiente confianza, ANTES de enviar el mensaje. Si
el usuario corrige la palabra, se guarda en el vocabulario del perfil
para que la próxima vez se reconozca sola. CAMBIO: si voice_input.py
detectó que la palabra dudosa se parece a un término ya conocido (ej.
"Esporí" -\> "Spore"), se precarga esa SUGERENCIA en vez de la
transcripción cruda -- así el usuario solo tiene que confirmar con Enter
en vez de volver a escribir "Spore" cada vez que Whisper lo transcribe
distinto.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `resultado: dict`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `conocido()`, `get()`, `CTkToplevel()`,
`title()`, `geometry()`, `minsize()`, `transient()`, `winfo_toplevel()`,
`grab_set()`, `CTkLabel()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `resultado: dict`

**Nota**\
Muestra un cuadro para confirmar o corregir una palabra que el micrófono
no transcribió con suficiente confianza, ANTES de enviar el mensaje. Si
el usuario corrige la palabra, se guarda en el vocabulario del perfil
para que la próxima vez se reconozca sola. CAMBIO: si voice_input.py
detectó que la palabra dudosa se parece a un término ya conocido (ej.
"Esporí" -\> "Spore"), se precarga esa SUGERENCIA en vez de la
transcripción cruda -- así el usuario solo tiene que confirmar con Enter
en vez de volver a escribir "Spore" cada vez que Whisper lo transcribe
distinto.

------------------------------------------------------------------------

### 329. `confirmar_y_enviar()`

**Tipo:** Función

**Firma**

``` python
 def confirmar_y_enviar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Normaliza texto antes de
algunas comparaciones o búsquedas. - Apoya su trabajo en `get()`,
`strip()`, `lower()`, `vez()`, `replace()`,
`guardar_correccion_vocabulario()`, `destroy()`,
`recibir_texto_de_voz()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`guardar_correccion_vocabulario()`, `recibir_texto_de_voz()`.

------------------------------------------------------------------------

### 330. `cancelar()`

**Tipo:** Función

**Firma**

``` python
 def cancelar():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `destroy()`, `_mostrar_toast()`,
`CTkButton()`, `pack()`, `bind()`, `confirmar_y_enviar()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_mostrar_toast()`, `confirmar_y_enviar()`.

------------------------------------------------------------------------

### 331. `recibir_texto_de_voz()`

**Tipo:** Función

**Firma**

``` python
 def recibir_texto_de_voz(self, texto: str):
```

**Qué hace**\
Se llama desde app_window.py cuando el pipeline de voz (Vosk +
verificación de hablante) ya transcribió y etiquetó un mensaje. Se mete
el texto en el campo de entrada, igual que si el usuario lo hubiera
tecleado, y se envía por el mismo camino de siempre (\_enviar_mensaje)
-- así no se duplica lógica de inyección de identidad, adjuntos, modo
código, etc.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `voz()`, `siempre()`, `cget()`,
`_mostrar_toast()`, `delete()`, `insert()`, `_enviar_mensaje()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`_mostrar_toast()`, `_enviar_mensaje()`.

**Nota**\
Se llama desde app_window.py cuando el pipeline de voz (Vosk +
verificación de hablante) ya transcribió y etiquetó un mensaje. Se mete
el texto en el campo de entrada, igual que si el usuario lo hubiera
tecleado, y se envía por el mismo camino de siempre (\_enviar_mensaje)
-- así no se duplica lógica de inyección de identidad, adjuntos, modo
código, etc.

------------------------------------------------------------------------

### 332. `_enviar_mensaje()`

**Tipo:** Función interna

**Firma**

``` python
 def _enviar_mensaje(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `cget()`, `get()`, `strip()`,
`inyectar_identidad_oculta()`, `basename()`, `_agregar_burbuja()`,
`delete()`, `_quitar_archivo()`, `_bloquear_ui()`, `Thread()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`inyectar_identidad_oculta()`, `_agregar_burbuja()`,
`_quitar_archivo()`, `_bloquear_ui()`.

------------------------------------------------------------------------

### 333. `_hilo_extraccion_e_inferencia()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_extraccion_e_inferencia(self, mensaje: str, ruta_archivo: str, modo_codigo: bool):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`,
`ruta_archivo: str`, `modo_codigo: bool`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`extraer_texto_archivo()`, `after()`, `pregunta()`,
`_obtener_respuesta()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `mensaje: str` - `ruta_archivo: str` -
`modo_codigo: bool`

**Funciones que usa o que están relacionadas**\
`extraer_texto_archivo()`, `_obtener_respuesta()`.

------------------------------------------------------------------------

### 334. `_obtener_respuesta()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_respuesta(self, mensaje: str, es_saludo_oculto: bool = False, texto_adjunto: str = "", modo_codigo: bool = False):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `mensaje: str`,
`es_saludo_oculto: bool = False`, `texto_adjunto: str = ""`,
`modo_codigo: bool = False`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`get()`, `invocar_ia()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `mensaje: str` - `es_saludo_oculto: bool = False` -
`texto_adjunto: str = ""` - `modo_codigo: bool = False`

**Funciones que usa o que están relacionadas**\
`invocar_ia()`.

------------------------------------------------------------------------

### 335. `_finalizar_respuesta()`

**Tipo:** Función interna

**Firma**

``` python
 def _finalizar_respuesta(self, autor: str, respuesta: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `autor: str`,
`respuesta: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_volver_a_modo_escritura()`,
`_agregar_burbuja()`, `_desbloquear_ui()`, `rápida()`, `SIEMPRE()`,
`mostrar_respuesta()`, `startswith()`, `hablar()`, `get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `autor: str` - `respuesta: str`

**Funciones que usa o que están relacionadas**\
`_volver_a_modo_escritura()`, `_agregar_burbuja()`, `_desbloquear_ui()`,
`mostrar_respuesta()`, `hablar()`.

------------------------------------------------------------------------

### 336. `_mostrar_alerta_autonoma()`

**Tipo:** Función interna

**Firma**

``` python
 def _mostrar_alerta_autonoma(self, texto: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `after()`, `hablar()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`hablar()`.

------------------------------------------------------------------------

## 15. Pestaña general

**Ruta:** `view/tabs/general_tab.py`\
**Funciones/métodos:** 28

**Dependencias que usa este módulo:** `threading`,
`customtkinter as ctk`, `tkinter`, `model.config_manager`,
`model.memory_manager`, `services.voice.voice_input`,
`services.voice.voice_output`, `view.avatar_widget`.

### 337. `__init__()`

**Tipo:** Método interno · **Clase:** `GeneralTab`

**Firma**

``` python
def __init__(self, master, config: dict, on_avatar_cambiado=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_construir_widgets()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `master` - `config: dict` - `on_avatar_cambiado=None`

**Funciones que usa o que están relacionadas**\
`_construir_widgets()`.

------------------------------------------------------------------------

### 338. `_construir_widgets()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_widgets(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `widgets()`, `winfo_children()`, `destroy()`,
`CTkScrollableFrame()`, `pack()`, `CTkLabel()`, `CTkFont()`,
`CTkFrame()`, `grid_columnconfigure()`, `CTkComboBox()`.

**Qué modifica o toca**\
`interfaz gráfica`, `reproducción/síntesis de voz`.

**Parámetros**

------------------------------------------------------------------------

### 339. `_on_avatar_seleccionado()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_avatar_seleccionado(self, nombre_avatar: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_avatar: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `guardar_configuracion()`,
`on_avatar_cambiado()`, `_mostrar_estado_perfil()`, `configure()`,
`after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `nombre_avatar: str`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`, `_mostrar_estado_perfil()`.

------------------------------------------------------------------------

### 340. `_mostrar_estado_perfil()`

**Tipo:** Método interno · **Clase:** `GeneralTab`

**Firma**

``` python
def _mostrar_estado_perfil(self, texto: str, color: str = "#3CB371"):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `texto: str`,
`color: str = "#3CB371"`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `texto: str` - `color: str = "#3CB371"`

------------------------------------------------------------------------

### 341. `_on_perfil_seleccionado()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_perfil_seleccionado(self, nombre_perfil: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_perfil: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `establecer_perfil_activo()`,
`cargar_configuracion()`, `Chat()`, `clear()`, `update()`,
`_construir_widgets()`, `_mostrar_estado_perfil()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_perfil: str`

**Funciones que usa o que están relacionadas**\
`establecer_perfil_activo()`, `cargar_configuracion()`,
`_construir_widgets()`, `_mostrar_estado_perfil()`.

------------------------------------------------------------------------

### 342. `_nuevo_perfil()`

**Tipo:** Función interna

**Firma**

``` python
 def _nuevo_perfil(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `CTkInputDialog()`, `get_input()`,
`strip()`, `crear_perfil()`, `establecer_perfil_activo()`,
`cargar_configuracion()`, `clear()`, `update()`, `_construir_widgets()`,
`_mostrar_estado_perfil()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`crear_perfil()`, `establecer_perfil_activo()`,
`cargar_configuracion()`, `_construir_widgets()`,
`_mostrar_estado_perfil()`.

------------------------------------------------------------------------

### 343. `_duplicar_perfil()`

**Tipo:** Función interna

**Firma**

``` python
 def _duplicar_perfil(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `CTkInputDialog()`,
`get_input()`, `strip()`, `guardada()`, `crear_perfil()`,
`establecer_perfil_activo()`, `cargar_configuracion()`, `clear()`,
`update()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`crear_perfil()`, `establecer_perfil_activo()`,
`cargar_configuracion()`.

------------------------------------------------------------------------

### 344. `_eliminar_perfil_actual()`

**Tipo:** Función interna

**Firma**

``` python
 def _eliminar_perfil_actual(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `listar_perfiles()`,
`_mostrar_estado_perfil()`, `eliminar_perfil()`,
`obtener_perfil_activo()`, `cargar_configuracion()`, `clear()`,
`update()`, `_construir_widgets()`, `MEMORIA()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`listar_perfiles()`, `_mostrar_estado_perfil()`, `eliminar_perfil()`,
`obtener_perfil_activo()`, `cargar_configuracion()`,
`_construir_widgets()`.

------------------------------------------------------------------------

### 345. `_seleccionar_carpeta()`

**Tipo:** Método interno · **Clase:** `GeneralTab`

**Firma**

``` python
def _seleccionar_carpeta(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `askdirectory()`, `delete()`,
`insert()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 346. `_guardar()`

**Tipo:** Función interna

**Firma**

``` python
 def _guardar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`,
`guardar_configuracion()`, `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`.

------------------------------------------------------------------------

### 347. `_configurar_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _configurar_voz(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`, `Thread()`,
`start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`start()`.

------------------------------------------------------------------------

### 348. `_hilo_configurar_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_configurar_voz(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `enrolar_voz_usuario()`,
`after()`, `_finalizar_configurar_voz()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`enrolar_voz_usuario()`, `_finalizar_configurar_voz()`.

------------------------------------------------------------------------

### 349. `_finalizar_configurar_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _finalizar_configurar_voz(self, exito: bool):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `exito: bool`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `after()`, `IA()`,
`_mostrar_estado_tts()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `exito: bool`

**Funciones que usa o que están relacionadas**\
`_mostrar_estado_tts()`.

------------------------------------------------------------------------

### 350. `_mostrar_estado_tts()`

**Tipo:** Método interno · **Clase:** `GeneralTab`

**Firma**

``` python
def _mostrar_estado_tts(self, texto: str, color: str = "#3CB371"):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `texto: str`,
`color: str = "#3CB371"`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `texto: str` - `color: str = "#3CB371"`

------------------------------------------------------------------------

### 351. `_refrescar_voces_tts()`

**Tipo:** Función interna

**Firma**

``` python
 def _refrescar_voces_tts(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `listar_voces_disponibles()`, `get()`,
`configure()`, `Thread()`, `start()`, `guardar_configuracion()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`listar_voces_disponibles()`, `start()`, `guardar_configuracion()`.

------------------------------------------------------------------------

### 352. `_hilo_forzar_descarga_default()`

**Tipo:** Función interna

**Firma**

``` python
 def _hilo_forzar_descarga_default(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en
`asegurar_piper_y_voz_default()`, `after()`, `_mostrar_estado_tts()`.

**Qué modifica o toca**\
`hilos/eventos`, `reproducción/síntesis de voz`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`asegurar_piper_y_voz_default()`, `_mostrar_estado_tts()`.

------------------------------------------------------------------------

### 353. `_on_voz_tts_seleccionada()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_voz_tts_seleccionada(self, nombre_voz: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_voz: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `guardar_configuracion()`,
`_mostrar_estado_tts()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_voz: str`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`, `_mostrar_estado_tts()`.

------------------------------------------------------------------------

### 354. `_on_cambio_velocidad()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_cambio_velocidad(self, valor):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `valor`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`,
`_guardar_ajuste_voz_debounced()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `valor`

**Funciones que usa o que están relacionadas**\
`_guardar_ajuste_voz_debounced()`.

------------------------------------------------------------------------

### 355. `_on_cambio_tono()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_cambio_tono(self, valor):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `valor`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`,
`_guardar_ajuste_voz_debounced()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `valor`

**Funciones que usa o que están relacionadas**\
`_guardar_ajuste_voz_debounced()`.

------------------------------------------------------------------------

### 356. `_guardar_ajuste_voz_debounced()`

**Tipo:** Función interna

**Firma**

``` python
 def _guardar_ajuste_voz_debounced(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `after_cancel()`, `after()`,
`guardar_configuracion()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`.

------------------------------------------------------------------------

### 357. `_probar_voz()`

**Tipo:** Función interna

**Firma**

``` python
 def _probar_voz(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `hablar()`, `get()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`hablar()`.

------------------------------------------------------------------------

### 358. `_agregar_dato_manual()`

**Tipo:** Función interna

**Firma**

``` python
 def _agregar_dato_manual(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`, `agregar_nota()`,
`delete()`, `_refrescar_memoria()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`agregar_nota()`, `_refrescar_memoria()`.

------------------------------------------------------------------------

### 359. `_refrescar_memoria()`

**Tipo:** Función interna

**Firma**

``` python
 def _refrescar_memoria(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `winfo_children()`, `destroy()`, `cargar_memoria()`,
`CTkLabel()`, `grid()`, `items()`, `join()`, `CTkFrame()`,
`grid_columnconfigure()`, `CTkFont()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`cargar_memoria()`.

------------------------------------------------------------------------

### 360. `_eliminar_dato()`

**Tipo:** Función interna

**Firma**

``` python
 def _eliminar_dato(self, clave: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `clave: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `eliminar_nota()`,
`_refrescar_memoria()`, `APRENDIDO()`, `_mostrar_estado_vocab()`,
`configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `clave: str`

**Funciones que usa o que están relacionadas**\
`eliminar_nota()`, `_refrescar_memoria()`, `_mostrar_estado_vocab()`.

------------------------------------------------------------------------

### 361. `_mostrar_estado_vocab()`

**Tipo:** Método interno · **Clase:** `GeneralTab`

**Firma**

``` python
def _mostrar_estado_vocab(self, texto: str, color: str = "#3CB371"):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `texto: str`,
`color: str = "#3CB371"`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `texto: str` - `color: str = "#3CB371"`

------------------------------------------------------------------------

### 362. `_refrescar_vocabulario()`

**Tipo:** Función interna

**Firma**

``` python
 def _refrescar_vocabulario(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `winfo_children()`, `destroy()`, `get()`, `CTkLabel()`,
`grid()`, `CTkFrame()`, `grid_columnconfigure()`, `CTkButton()`,
`_eliminar_palabra_vocab()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_eliminar_palabra_vocab()`.

------------------------------------------------------------------------

### 363. `_agregar_palabra_vocab()`

**Tipo:** Función interna

**Firma**

``` python
 def _agregar_palabra_vocab(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`, `lower()`,
`_mostrar_estado_vocab()`, `append()`, `guardar_configuracion()`,
`delete()`, `_refrescar_vocabulario()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_mostrar_estado_vocab()`, `guardar_configuracion()`,
`_refrescar_vocabulario()`.

------------------------------------------------------------------------

### 364. `_eliminar_palabra_vocab()`

**Tipo:** Función interna

**Firma**

``` python
 def _eliminar_palabra_vocab(self, palabra: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `palabra: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `lower()`,
`guardar_configuracion()`, `_refrescar_vocabulario()`,
`_mostrar_estado_vocab()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `palabra: str`

**Funciones que usa o que están relacionadas**\
`guardar_configuracion()`, `_refrescar_vocabulario()`,
`_mostrar_estado_vocab()`.

------------------------------------------------------------------------

## 16. Pestaña de programas

**Ruta:** `view/tabs/programs_tab.py`\
**Funciones/métodos:** 8

**Dependencias que usa este módulo:** `os`, `tkinter`,
`customtkinter as ctk`, `model.config_manager`.

### 365. `__init__()`

**Tipo:** Método interno · **Clase:** `ProgramsTab`

**Firma**

``` python
def __init__(self, master, config: dict):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_construir_formulario()`,
`_construir_lista()`, `_refrescar_lista()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `master` - `config: dict`

**Funciones que usa o que están relacionadas**\
`_construir_formulario()`, `_construir_lista()`, `_refrescar_lista()`.

------------------------------------------------------------------------

### 366. `_construir_formulario()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_formulario(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `CTkLabel()`, `CTkFont()`,
`pack()`, `CTkEntry()`, `corto()`, `CTkFrame()`,
`grid_columnconfigure()`, `ejecutable()`, `grid()`, `CTkButton()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 367. `_examinar_archivo()`

**Tipo:** Función interna

**Firma**

``` python
 def _examinar_archivo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `askopenfilename()`, `delete()`,
`insert()`, `get()`, `strip()`, `splitext()`, `basename()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 368. `_agregar_programa()`

**Tipo:** Función interna

**Firma**

``` python
 def _agregar_programa(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `get()`, `strip()`,
`_mostrar_estado()`, `exists()`, `agregar_programa()`, `delete()`,
`_refrescar_lista()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_mostrar_estado()`, `agregar_programa()`, `_refrescar_lista()`.

------------------------------------------------------------------------

### 369. `_mostrar_estado()`

**Tipo:** Función interna

**Firma**

``` python
 def _mostrar_estado(self, texto: str, error: bool = False):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`,
`error: bool = False`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `texto: str` - `error: bool = False`

------------------------------------------------------------------------

### 370. `_construir_lista()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_lista(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `CTkLabel()`, `CTkFont()`,
`pack()`, `CTkScrollableFrame()`, `grid_columnconfigure()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 371. `_refrescar_lista()`

**Tipo:** Función interna

**Firma**

``` python
 def _refrescar_lista(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `winfo_children()`, `destroy()`, `get()`, `CTkLabel()`,
`grid()`, `items()`, `CTkFrame()`, `grid_columnconfigure()`,
`CTkFont()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

------------------------------------------------------------------------

### 372. `_eliminar_programa()`

**Tipo:** Función interna

**Firma**

``` python
 def _eliminar_programa(self, nombre: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `eliminar_programa()`,
`_refrescar_lista()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre: str`

**Funciones que usa o que están relacionadas**\
`eliminar_programa()`, `_refrescar_lista()`.

------------------------------------------------------------------------

## 17. Ventana principal y controles de interfaz

**Ruta:** `view/main_window.py`\
**Funciones/métodos:** 65

**Dependencias que usa este módulo:** `threading`, `textwrap`,
`tkinter as tk`, `customtkinter as ctk`, `services.piston_launcher`,
`model.config_manager`, `view.tabs.general_tab`,
`view.tabs.programs_tab`, `view.tabs.chat_tab`, `ctypes`,
`services.voice.voice_input`, `view.loading_dialog`,
`services.voice.voice_model_downloader`, `utils.paths_utils`.

### 373. `_desvincular_propietario()`

**Tipo:** Función interna

**Firma**

``` python
 def _desvincular_propietario(hwnd: int):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `hwnd: int`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`SetWindowLongPtrW()`, `SetWindowLongW()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `hwnd: int`

------------------------------------------------------------------------

### 374. `_forzar_topmost_real()`

**Tipo:** Función interna

**Firma**

``` python
 def _forzar_topmost_real(hwnd: int):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `hwnd: int`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`SetWindowPos()`, `owner()`, `Toplevel()`, `Tk()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `hwnd: int`

------------------------------------------------------------------------

### 375. `_obtener_alto_trabajo()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_alto_trabajo(alto_pantalla: int) -> int:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `alto_pantalla: int`.

**Qué devuelve**\
`int`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`RECT()`, `SystemParametersInfoW()`, `byref()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `alto_pantalla: int`

------------------------------------------------------------------------

### 376. `_obtener_factor_escala()`

**Tipo:** Función interna

**Firma**

``` python
 def _obtener_factor_escala() -> float:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`float`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`GetDpiForSystem()`, `GetDC()`, `GetDeviceCaps()`, `ReleaseDC()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 377. `__init__()`

**Tipo:** Método interno · **Clase:** `CajonDeslizante`

**Firma**

``` python
def __init__(self, root, borde: str, titulo: str, constructor_contenido, ancho: int, alto: int, escala: float = 1.0):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `in()`, `_e()`, `Canvas()`,
`_dibujar_pestana()`, `CTkFrame()`, `pack_propagate()`,
`constructor_contenido()`, `pack()`, `_colocar_pestana()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `root` - `borde: str` - `titulo: str` -
`constructor_contenido` - `ancho: int` - `alto: int` -
`escala: float = 1.0`

**Funciones que usa o que están relacionadas**\
`_e()`, `_dibujar_pestana()`, `_colocar_pestana()`.

------------------------------------------------------------------------

### 378. `_e()`

**Tipo:** Función interna

**Firma**

``` python
 def _e(self, valor):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `valor`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Ejecuta la lógica propia de la operación y entrega
el resultado al código que la llamó.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `valor`

------------------------------------------------------------------------

### 379. `_dibujar_pestana()`

**Tipo:** Función interna

**Firma**

``` python
 def _dibujar_pestana(self, resaltado: bool):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `resaltado: bool`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `delete()`, `_e()`, `create_polygon()`,
`create_line()`, `create_text()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `resaltado: bool`

**Funciones que usa o que están relacionadas**\
`_e()`.

------------------------------------------------------------------------

### 380. `actualizar_hover_por_posicion()`

**Tipo:** Función

**Firma**

``` python
 def actualizar_hover_por_posicion(self, x: int, y: int):
```

**Qué hace**\
Actualiza el estado visual o interno de un componente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `x: int`, `y: int`.

**Qué devuelve**\
Un booleano en los caminos que representan éxito o fallo.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_punto_dentro()`, `_dibujar_pestana()`, `_animar_hacia()`,
`winfo_ismapped()`, `winfo_rootx()`, `winfo_rooty()`, `winfo_width()`,
`winfo_height()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `x: int` - `y: int`

**Funciones que usa o que están relacionadas**\
`_punto_dentro()`, `_dibujar_pestana()`, `_animar_hacia()`.

------------------------------------------------------------------------

### 381. `_punto_dentro()`

**Tipo:** Método interno · **Clase:** `CajonDeslizante`

**Firma**

``` python
def _punto_dentro(widget, x: int, y: int) -> bool:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia y recibe `widget`, `x: int`, `y: int`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`winfo_ismapped()`, `winfo_rootx()`, `winfo_rooty()`, `winfo_width()`,
`winfo_height()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `widget` - `x: int` - `y: int`

------------------------------------------------------------------------

### 382. `_colocar_pestana()`

**Tipo:** Función interna

**Firma**

``` python
 def _colocar_pestana(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `place_forget()`, `_e()`, `place()`,
`call()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_e()`.

------------------------------------------------------------------------

### 383. `_colocar_panel()`

**Tipo:** Función interna

**Firma**

``` python
 def _colocar_panel(self, fraccion: float):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `fraccion: float`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `place()`, `lift()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `fraccion: float`

------------------------------------------------------------------------

### 384. `_animar_hacia()`

**Tipo:** Función interna

**Firma**

``` python
 def _animar_hacia(self, objetivo: float):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `objetivo: float`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_paso_animacion()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `objetivo: float`

**Funciones que usa o que están relacionadas**\
`_paso_animacion()`.

------------------------------------------------------------------------

### 385. `_paso_animacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _paso_animacion(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `place_forget()`, `_colocar_panel()`,
`after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_colocar_panel()`.

------------------------------------------------------------------------

### 386. `set_visible_global()`

**Tipo:** Función

**Firma**

``` python
 def set_visible_global(self, visible: bool):
```

**Qué hace**\
Establece o modifica un valor de configuración o estado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `visible: bool`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_colocar_pestana()`, `place_forget()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `visible: bool`

**Funciones que usa o que están relacionadas**\
`_colocar_pestana()`.

------------------------------------------------------------------------

### 387. `__init__()`

**Tipo:** Función interna

**Firma**

``` python
 def __init__(self, root, on_enviar_callback, x_inicial: int, y_inicial: int, on_regenerar_callback=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `root`,
`on_enviar_callback`, `x_inicial: int`, `y_inicial: int`,
`on_regenerar_callback=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Controla errores con `try/except` en lugar de dejar que todos los fallos
lleguen al nivel superior. - Apoya su trabajo en `esc()`, `Toplevel()`,
`withdraw()`, `overrideredirect()`, `geometry()`, `Tk()`,
`update_idletasks()`, `winfo_id()`, `_forzar_topmost_real()`, `Alfa()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `root` - `on_enviar_callback` - `x_inicial: int` -
`y_inicial: int` - `on_regenerar_callback=None`

**Funciones que usa o que están relacionadas**\
`esc()`, `_forzar_topmost_real()`.

------------------------------------------------------------------------

### 388. `_forzar_foco_os()`

**Tipo:** Función interna

**Firma**

``` python
 def _forzar_foco_os(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`winfo_id()`, `SetForegroundWindow()`, `focus_force()`, `focus_set()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 389. `_click_entry()`

**Tipo:** Función interna

**Firma**

``` python
 def _click_entry(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `cget()`, `_forzar_foco_os()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_forzar_foco_os()`.

------------------------------------------------------------------------

### 390. `_on_mouse_enter()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_mouse_enter(self, _event=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_event=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_actualizar_alpha_objetivo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `_event=None`

**Funciones que usa o que están relacionadas**\
`_actualizar_alpha_objetivo()`.

------------------------------------------------------------------------

### 391. `_on_mouse_leave()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_mouse_leave(self, _event=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_event=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_actualizar_alpha_objetivo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `_event=None`

**Funciones que usa o que están relacionadas**\
`_actualizar_alpha_objetivo()`.

------------------------------------------------------------------------

### 392. `_on_focus_in()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_focus_in(self, _event=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_event=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_actualizar_alpha_objetivo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `_event=None`

**Funciones que usa o que están relacionadas**\
`_actualizar_alpha_objetivo()`.

------------------------------------------------------------------------

### 393. `_on_focus_out()`

**Tipo:** Función interna

**Firma**

``` python
 def _on_focus_out(self, _event=None):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `_event=None`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_actualizar_alpha_objetivo()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `_event=None`

**Funciones que usa o que están relacionadas**\
`_actualizar_alpha_objetivo()`.

------------------------------------------------------------------------

### 394. `_actualizar_alpha_objetivo()`

**Tipo:** Función interna

**Firma**

``` python
 def _actualizar_alpha_objetivo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_programar_fade()`, `configure()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_programar_fade()`.

------------------------------------------------------------------------

### 395. `_programar_fade()`

**Tipo:** Función interna

**Firma**

``` python
 def _programar_fade(self, objetivo: float):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `objetivo: float`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_paso_fade()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `objetivo: float`

**Funciones que usa o que están relacionadas**\
`_paso_fade()`.

------------------------------------------------------------------------

### 396. `_click_regenerar()`

**Tipo:** Función interna

**Firma**

``` python
 def _click_regenerar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `cget()`, `on_regenerar_callback()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 397. `_paso_fade()`

**Tipo:** Función interna

**Firma**

``` python
 def _paso_fade(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`attributes()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

------------------------------------------------------------------------

### 398. `_iniciar_arrastre()`

**Tipo:** Función interna

**Firma**

``` python
 def _iniciar_arrastre(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `winfo_x()`, `winfo_y()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `event`

------------------------------------------------------------------------

### 399. `_arrastrar()`

**Tipo:** Función interna

**Firma**

``` python
 def _arrastrar(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `winfo_width()`,
`winfo_height()`, `geometry()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `event`

------------------------------------------------------------------------

### 400. `_enviar()`

**Tipo:** Función interna

**Firma**

``` python
 def _enviar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `cget()`, `get()`, `strip()`,
`delete()`, `configure()`, `on_enviar_callback()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 401. `_volver_a_modo_escritura()`

**Tipo:** Función interna

**Firma**

``` python
 def _volver_a_modo_escritura(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_cancelar_timer()`,
`pack_forget()`, `configure()`, `delete()`, `pack()`,
`_actualizar_alpha_objetivo()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_cancelar_timer()`, `_actualizar_alpha_objetivo()`.

------------------------------------------------------------------------

### 402. `mostrar_respuesta()`

**Tipo:** Función

**Firma**

``` python
 def mostrar_respuesta(self, texto: str):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`,
`_volver_a_modo_escritura()`, `_cancelar_timer()`,
`_partir_en_lineas()`, `_actualizar_alpha_objetivo()`, `pack_forget()`,
`pack()`, `_mostrar_siguiente_linea()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`_volver_a_modo_escritura()`, `_cancelar_timer()`,
`_partir_en_lineas()`, `_actualizar_alpha_objetivo()`,
`_mostrar_siguiente_linea()`.

------------------------------------------------------------------------

### 403. `_partir_en_lineas()`

**Tipo:** Función interna

**Firma**

``` python
 def _partir_en_lineas(self, texto: str) -> list:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Normaliza
texto antes de algunas comparaciones o búsquedas. - Apoya su trabajo en
`splitlines()`, `strip()`, `wrap()`, `extend()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

------------------------------------------------------------------------

### 404. `_mostrar_siguiente_linea()`

**Tipo:** Función interna

**Firma**

``` python
 def _mostrar_siguiente_linea(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `after()`, `configure()`, `split()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

------------------------------------------------------------------------

### 405. `_cancelar_timer()`

**Tipo:** Función interna

**Firma**

``` python
 def _cancelar_timer(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`after_cancel()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 406. `ocultar()`

**Tipo:** Función

**Firma**

``` python
 def ocultar(self):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `withdraw()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 407. `mostrar()`

**Tipo:** Función

**Firma**

``` python
 def mostrar(self):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `deiconify()`,
`_forzar_topmost_real()`, `winfo_id()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_forzar_topmost_real()`.

------------------------------------------------------------------------

### 408. `__init__()`

**Tipo:** Método interno · **Clase:** `InterfazZerai`

**Firma**

``` python
def __init__(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`overrideredirect()`, `attributes()`, `configure()`, `OK()`,
`_obtener_factor_escala()`, `winfo_screenwidth()`,
`_obtener_alto_trabajo()`, `winfo_screenheight()`, `geometry()`,
`cargar_configuracion()`.

**Qué modifica o toca**\
`hilos/eventos`, `registro por consola`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_obtener_factor_escala()`, `_obtener_alto_trabajo()`,
`cargar_configuracion()`.

------------------------------------------------------------------------

### 409. `esc()`

**Tipo:** Función

**Firma**

``` python
 def esc(self, valor):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `valor`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Ejecuta la lógica propia de la operación y entrega
el resultado al código que la llamó.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `valor`

------------------------------------------------------------------------

### 410. `_preparar_piston()`

**Tipo:** Función interna

**Firma**

``` python
 def _preparar_piston(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `piston_ya_listo()`,
`docker_disponible()`, `aviso_docker_ya_visto()`,
`DialogoDockerFaltante()`, `DialogoCarga()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`piston_ya_listo()`, `docker_disponible()`, `aviso_docker_ya_visto()`.

------------------------------------------------------------------------

### 411. `_tarea()`

**Tipo:** Función interna

**Firma**

``` python
 def _tarea():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`iniciar_piston()`, `actualizar_progreso()`, `cerrar()`, `after()`,
`Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`iniciar_piston()`, `actualizar_progreso()`, `cerrar()`, `start()`.

------------------------------------------------------------------------

### 412. `_monitorear_hover()`

**Tipo:** Función interna

**Firma**

``` python
 def _monitorear_hover(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `_actualizar_geometria()`, `winfo_pointerxy()`,
`actualizar_hover_por_posicion()`, `actualizar_mirada()`,
`_forzar_topmost_real()`, `winfo_id()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_actualizar_geometria()`, `actualizar_hover_por_posicion()`,
`actualizar_mirada()`, `_forzar_topmost_real()`.

------------------------------------------------------------------------

### 413. `_actualizar_geometria()`

**Tipo:** Función interna

**Firma**

``` python
 def _actualizar_geometria(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `winfo_screenwidth()`, `_obtener_alto_trabajo()`,
`winfo_screenheight()`, `geometry()`, `_colocar_pestana()`,
`_colocar_panel()`, `winfo_width()`, `esc()`, `winfo_height()`,
`winfo_x()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_obtener_alto_trabajo()`, `_colocar_pestana()`, `_colocar_panel()`,
`esc()`.

------------------------------------------------------------------------

### 414. `_construir_cajones()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_cajones(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `esc()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`esc()`.

------------------------------------------------------------------------

### 415. `_crear_chat_tab()`

**Tipo:** Función interna

**Firma**

``` python
 def _crear_chat_tab(master):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `master`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Apoya su trabajo en `ChatTab()`,
`CajonDeslizante()`, `GeneralTab()`, `cambiar_avatar()`, `esc()`,
`ProgramsTab()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `master`

**Funciones que usa o que están relacionadas**\
`cambiar_avatar()`, `esc()`.

------------------------------------------------------------------------

### 416. `_construir_boton_maestro()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_boton_maestro(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `CTkFrame()`, `esc()`, `pack()`, `CTkButton()`,
`CTkFont()`, `place()`, `lift()`, `in()`, `bind()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`esc()`.

------------------------------------------------------------------------

### 417. `_construir_caja_rapida()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_caja_rapida(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `esc()`, `CajaEscrituraRapida()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`esc()`.

------------------------------------------------------------------------

### 418. `_regenerar_desde_caja_rapida()`

**Tipo:** Función interna

**Firma**

``` python
 def _regenerar_desde_caja_rapida(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_regenerar_ultima_respuesta()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_regenerar_ultima_respuesta()`.

------------------------------------------------------------------------

### 419. `_construir_boton_restaurar()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_boton_restaurar(self):
```

**Qué hace**\
Botón pequeño, invisible hasta que se minimiza todo. Es la ÚNICA forma
de volver a mostrar la interfaz una vez que el botón maestro también se
esconde -- sin esto, minimizar "todo" dejaría la app inalcanzable.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `CTkButton()`, `esc()`,
`CTkFont()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`esc()`.

**Nota**\
Botón pequeño, invisible hasta que se minimiza todo. Es la ÚNICA forma
de volver a mostrar la interfaz una vez que el botón maestro también se
esconde -- sin esto, minimizar "todo" dejaría la app inalcanzable.

------------------------------------------------------------------------

### 420. `_minimizar_todo()`

**Tipo:** Función interna

**Firma**

``` python
 def _minimizar_todo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `winfo_x()`, `winfo_y()`,
`_set_drawers_visibles()`, `_set_avatar_visible()`, `ocultar()`,
`place_forget()`, `place()`, `lift()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_set_drawers_visibles()`, `_set_avatar_visible()`, `ocultar()`.

------------------------------------------------------------------------

### 421. `_restaurar_todo()`

**Tipo:** Función interna

**Firma**

``` python
 def _restaurar_todo(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `place_forget()`, `or()`, `place()`,
`lift()`, `_set_drawers_visibles()`, `_set_avatar_visible()`,
`mostrar()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_set_drawers_visibles()`, `_set_avatar_visible()`, `mostrar()`.

------------------------------------------------------------------------

### 422. `_construir_avatar()`

**Tipo:** Función interna

**Firma**

``` python
 def _construir_avatar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `esc()`, `VentanaAvatar()`,
`get()`, `establecer_callbacks_animacion()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`esc()`, `establecer_callbacks_animacion()`.

------------------------------------------------------------------------

### 423. `_enviar_desde_caja_rapida()`

**Tipo:** Función interna

**Firma**

``` python
 def _enviar_desde_caja_rapida(self, texto: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `recibir_texto_de_voz()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Funciones que usa o que están relacionadas**\
`recibir_texto_de_voz()`.

------------------------------------------------------------------------

### 424. `_iniciar_arrastre()`

**Tipo:** Función interna

**Firma**

``` python
 def _iniciar_arrastre(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `winfo_x()`, `winfo_y()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `event`

------------------------------------------------------------------------

### 425. `_arrastrar_boton()`

**Tipo:** Función interna

**Firma**

``` python
 def _arrastrar_boton(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `winfo_width()`, `esc()`,
`winfo_height()`, `place()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `event`

**Funciones que usa o que están relacionadas**\
`esc()`.

------------------------------------------------------------------------

### 426. `_soltar_arrastre()`

**Tipo:** Función interna

**Firma**

``` python
 def _soltar_arrastre(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Ejecuta la lógica propia de la operación y entrega
el resultado al código que la llamó.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `event`

------------------------------------------------------------------------

### 427. `_soltar_boton_maestro()`

**Tipo:** Función interna

**Firma**

``` python
 def _soltar_boton_maestro(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `after_cancel()`,
`_alternar_avatar()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `event`

**Funciones que usa o que están relacionadas**\
`_alternar_avatar()`.

------------------------------------------------------------------------

### 428. `_ejecutar_clic_simple()`

**Tipo:** Función interna

**Firma**

``` python
 def _ejecutar_clic_simple(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_ciclo_visibilidad()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_ciclo_visibilidad()`.

------------------------------------------------------------------------

### 429. `_ciclo_visibilidad()`

**Tipo:** Función interna

**Firma**

``` python
 def _ciclo_visibilidad(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_set_avatar_visible()`,
`_set_drawers_visibles()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_set_avatar_visible()`, `_set_drawers_visibles()`.

------------------------------------------------------------------------

### 430. `_set_drawers_visibles()`

**Tipo:** Función interna

**Firma**

``` python
 def _set_drawers_visibles(self, visible: bool):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `visible: bool`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Recorre los datos y repite la parte necesaria. -
Apoya su trabajo en `set_visible_global()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `visible: bool`

**Funciones que usa o que están relacionadas**\
`set_visible_global()`.

------------------------------------------------------------------------

### 431. `_set_avatar_visible()`

**Tipo:** Función interna

**Firma**

``` python
 def _set_avatar_visible(self, visible: bool):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `visible: bool`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `set_visible()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `visible: bool`

**Funciones que usa o que están relacionadas**\
`set_visible()`.

------------------------------------------------------------------------

### 432. `_alternar_avatar()`

**Tipo:** Función interna

**Firma**

``` python
 def _alternar_avatar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `_set_avatar_visible()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_set_avatar_visible()`.

------------------------------------------------------------------------

### 433. `_cerrar_aplicacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _cerrar_aplicacion(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`quit()`, `destroy()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 434. `_alternar_microfono()`

**Tipo:** Función interna

**Firma**

``` python
 def _alternar_microfono(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `Thread()`, `start()`,
`detener_grabacion()`, `modelo_ya_existe()`,
`_descargar_modelo_y_luego_procesar()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`start()`, `detener_grabacion()`, `modelo_ya_existe()`,
`_descargar_modelo_y_luego_procesar()`.

------------------------------------------------------------------------

### 435. `_descargar_modelo_y_luego_procesar()`

**Tipo:** Función interna

**Firma**

``` python
 def _descargar_modelo_y_luego_procesar(self, audio):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `audio`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `DialogoCarga()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `audio`

------------------------------------------------------------------------

### 436. `_tarea_descarga()`

**Tipo:** Función interna

**Firma**

``` python
 def _tarea_descarga():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`descargar_modelo_voz()`, `cerrar()`, `_procesar_grabacion()`,
`actualizar_progreso()`, `after()`, `Thread()`, `start()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`descargar_modelo_voz()`, `cerrar()`, `_procesar_grabacion()`,
`actualizar_progreso()`, `start()`.

------------------------------------------------------------------------

### 437. `_procesar_grabacion()`

**Tipo:** Función interna

**Firma**

``` python
 def _procesar_grabacion(self, audio):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `audio`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `procesar_audio()`, `get()`, `after()`,
`solicitar_confirmacion_voz()`, `recibir_texto_de_voz()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `audio`

**Funciones que usa o que están relacionadas**\
`procesar_audio()`, `solicitar_confirmacion_voz()`,
`recibir_texto_de_voz()`.

------------------------------------------------------------------------

## 18. Avatares e interfaz de Docker

**Ruta:** `view/avatar.py + view/dialogos relacionados`\
**Funciones/métodos:** 20

**Dependencias que usa este módulo:** `os`, `tkinter as tk`, `PIL`,
`math`, `utils.paths_utils`, `webbrowser`, `customtkinter as ctk`.

### 438. `listar_avatares()`

**Tipo:** Función

**Firma**

``` python
def listar_avatares() -> list:
```

**Qué hace**\
Obtiene una lista de elementos disponibles.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`list`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Apoya su
trabajo en `isdir()`, `listdir()`, `join()`, `exists()`, `append()`.

**Qué modifica o toca**\
`archivos/carpetas`.

**Parámetros**\
Ninguno.

------------------------------------------------------------------------

### 439. `ruta_carpeta_avatar()`

**Tipo:** Función

**Firma**

``` python
 def ruta_carpeta_avatar(nombre_avatar: str) -> str:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_avatar: str`.

**Qué devuelve**\
`str`.

**Cómo funciona** - Apoya su trabajo en `join()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `nombre_avatar: str`

------------------------------------------------------------------------

### 440. `__init__()`

**Tipo:** Método interno · **Clase:** `VentanaAvatar`

**Firma**

``` python
def __init__(self, root, nombre_avatar: str, x_inicial: int, y_inicial: int):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `esc()`, `pivote()`, `capa()`,
`cambiar_avatar()`, `rotan()`, `Mirada()`, `cuerpo()`, `Bobbing()`,
`Toplevel()`, `withdraw()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `root` - `nombre_avatar: str` - `x_inicial: int` -
`y_inicial: int`

**Funciones que usa o que están relacionadas**\
`esc()`, `cambiar_avatar()`.

------------------------------------------------------------------------

### 441. `_actualizar_capa_canvas()`

**Tipo:** Función interna

**Firma**

``` python
 def _actualizar_capa_canvas(self, item_id, imagen):
```

**Qué hace**\
Helper para actualizar una capa del canvas o esconderla si no hay
imagen.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `item_id`, `imagen`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `itemconfig()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `item_id` - `imagen`

**Nota**\
Helper para actualizar una capa del canvas o esconderla si no hay
imagen.

------------------------------------------------------------------------

### 442. `cambiar_avatar()`

**Tipo:** Función

**Firma**

``` python
 def cambiar_avatar(self, nombre_avatar: str):
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `nombre_avatar: str`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `ruta_carpeta_avatar()`, `isdir()`,
`_actualizar_capa_canvas()`, `rigidas()`, `_generar_cache_rotaciones()`,
`get()`, `maximo()`, `_cargar()`, `coords()`, `_refrescar_capa_boca()`.

**Qué modifica o toca**\
`registro por consola`.

**Parámetros** - `nombre_avatar: str`

**Funciones que usa o que están relacionadas**\
`ruta_carpeta_avatar()`, `_actualizar_capa_canvas()`,
`_generar_cache_rotaciones()`, `_cargar()`, `_refrescar_capa_boca()`.

------------------------------------------------------------------------

### 443. `_cargar()`

**Tipo:** Función interna

**Firma**

``` python
 def _cargar(self, carpeta: str, archivo: str):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `carpeta: str`,
`archivo: str`.

**Qué devuelve**\
Puede devolver `None` si no hay nada que devolver.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`join()`, `exists()`, `convert()`, `resize()`, `PhotoImage()`.

**Qué modifica o toca**\
`archivos/carpetas`, `registro por consola`.

**Parámetros** - `carpeta: str` - `archivo: str`

------------------------------------------------------------------------

### 444. `_generar_cache_rotaciones()`

**Tipo:** Función interna

**Firma**

``` python
 def _generar_cache_rotaciones(self, carpeta: str, archivo: str) -> dict:
```

**Qué hace**\
Genera {angulo_entero: PhotoImage} pre-rotado en pasos de
PASO_ANGULO_CACHE_GRADOS. Se llama una vez por avatar (no por frame): el
costo de PIL se paga al cargar, no en el loop de 60fps. fillcolor
transparente explicito para evitar el borde oscuro que PIL puede dejar
en RGBA al rotar con resample bicubico.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `carpeta: str`,
`archivo: str`.

**Qué devuelve**\
`dict`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `avatar()`, `join()`, `exists()`,
`convert()`, `resize()`, `rotate()`, `PhotoImage()`.

**Qué modifica o toca**\
`archivos/carpetas`, `registro por consola`.

**Parámetros** - `carpeta: str` - `archivo: str`

**Nota**\
Genera {angulo_entero: PhotoImage} pre-rotado en pasos de
PASO_ANGULO_CACHE_GRADOS. Se llama una vez por avatar (no por frame): el
costo de PIL se paga al cargar, no en el loop de 60fps. fillcolor
transparente explicito para evitar el borde oscuro que PIL puede dejar
en RGBA al rotar con resample bicubico.

------------------------------------------------------------------------

### 445. `_angulo_cacheado()`

**Tipo:** Función interna

**Firma**

``` python
 def _angulo_cacheado(self, angulo_float: float) -> int:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `angulo_float: float`.

**Qué devuelve**\
`int`.

**Cómo funciona** - Aprovecha o actualiza una caché para evitar trabajo
repetido.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `angulo_float: float`

------------------------------------------------------------------------

### 446. `actualizar_mirada()`

**Tipo:** Función

**Firma**

``` python
 def actualizar_mirada(self, cursor_x: int, cursor_y: int):
```

**Qué hace**\
Calcula, a partir de la misma posicion de cursor, el objetivo de las
pupilas Y el objetivo de traslacion/inclinacion del cuerpo. Ya no
depende de que exista pupilas.png: el cuerpo debe poder inclinarse
aunque el avatar no tenga capa de pupilas.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `cursor_x: int`,
`cursor_y: int`.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `winfo_x()`, `winfo_y()`, `hypot()`,
`sutil()`, `angulo()`, `rotate()`, `derecha()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `cursor_x: int` - `cursor_y: int`

**Nota**\
Calcula, a partir de la misma posicion de cursor, el objetivo de las
pupilas Y el objetivo de traslacion/inclinacion del cuerpo. Ya no
depende de que exista pupilas.png: el cuerpo debe poder inclinarse
aunque el avatar no tenga capa de pupilas.

------------------------------------------------------------------------

### 447. `_animar_avatar()`

**Tipo:** Función interna

**Firma**

``` python
 def _animar_avatar(self):
```

**Qué hace**\
Unico loop de 16ms que gobierna los 4 sistemas de movimiento: pupilas,
traslacion de cuerpo, angulo de inclinacion y bobbing. Todo se aplica en
el mismo tick para que las capas nunca se desincronicen entre si.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `Suavizado()`, `_angulo_cacheado()`,
`itemconfig()`, `coords()`, `imagen()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_angulo_cacheado()`.

**Nota**\
Unico loop de 16ms que gobierna los 4 sistemas de movimiento: pupilas,
traslacion de cuerpo, angulo de inclinacion y bobbing. Todo se aplica en
el mismo tick para que las capas nunca se desincronicen entre si.

------------------------------------------------------------------------

### 448. `hablar_iniciar()`

**Tipo:** Función

**Firma**

``` python
 def hablar_iniciar(self):
```

**Qué hace**\
Envía texto al sistema de síntesis de voz.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `_paso_boca()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_paso_boca()`.

------------------------------------------------------------------------

### 449. `hablar_detener()`

**Tipo:** Función

**Firma**

``` python
 def hablar_detener(self):
```

**Qué hace**\
Envía texto al sistema de síntesis de voz.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`after_cancel()`, `_refrescar_capa_boca()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_refrescar_capa_boca()`.

------------------------------------------------------------------------

### 450. `_paso_boca()`

**Tipo:** Función interna

**Firma**

``` python
 def _paso_boca(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `_refrescar_capa_boca()`, `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_refrescar_capa_boca()`.

------------------------------------------------------------------------

### 451. `_refrescar_capa_boca()`

**Tipo:** Función interna

**Firma**

``` python
 def _refrescar_capa_boca(self):
```

**Qué hace**\
Solo controla visibilidad (normal/hidden). La imagen (angulo rotado) la
actualiza \_animar_avatar en cada frame mientras esta visible -- ver
comentario ahi.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Aprovecha o actualiza una caché para evitar trabajo
repetido. - Apoya su trabajo en `visibilidad()`, `imagen()`,
`itemconfig()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Nota**\
Solo controla visibilidad (normal/hidden). La imagen (angulo rotado) la
actualiza \_animar_avatar en cada frame mientras esta visible -- ver
comentario ahi.

------------------------------------------------------------------------

### 452. `set_visible()`

**Tipo:** Función

**Firma**

``` python
 def set_visible(self, visible: bool):
```

**Qué hace**\
Establece o modifica un valor de configuración o estado.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `visible: bool`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `deiconify()`, `withdraw()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `visible: bool`

------------------------------------------------------------------------

### 453. `es_visible()`

**Tipo:** Función

**Firma**

``` python
 def es_visible(self) -> bool:
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Ejecuta la lógica propia de la operación y entrega
el resultado al código que la llamó.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

------------------------------------------------------------------------

### 454. `_iniciar_arrastre()`

**Tipo:** Función interna

**Firma**

``` python
 def _iniciar_arrastre(self, event):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `winfo_x()`, `winfo_y()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `event`

------------------------------------------------------------------------

### 455. `_arrastrar()`

**Tipo:** Función interna

**Firma**

``` python
 def _arrastrar(self, event):
```

**Qué hace**\
" view/dialogo_docker_faltante.py Diálogo informativo (NO de
carga/progreso) que se muestra cuando el usuario intenta usar el "Modo
código" pero Docker no está instalado en su equipo. A diferencia de
DialogoCarga (que anima una tarea en curso), este diálogo es estático:
explica el porqué, da instrucciones paso a paso, dos líneas de
términos/condición del uso de Docker, y ofrece un botón directo a la
página oficial de descarga. Se muestra UNA sola vez por instalación (a
menos que el usuario borre la carpeta de datos de la app), controlado
por marcar_aviso_docker_visto() en utils/paths_utils.py.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `event`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `geometry()`, `informativo()`,
`DialogoCarga()`, `instalación()`, `marcar_aviso_docker_visto()`.

**Qué modifica o toca**\
`red o recursos externos`, `procesos externos`, `interfaz gráfica`.

**Parámetros** - `event`

**Funciones que usa o que están relacionadas**\
`marcar_aviso_docker_visto()`.

**Nota**\
" view/dialogo_docker_faltante.py Diálogo informativo (NO de
carga/progreso) que se muestra cuando el usuario intenta usar el "Modo
código" pero Docker no está instalado en su equipo. A diferencia de
DialogoCarga (que anima una tarea en curso), este diálogo es estático:
explica el porqué, da instrucciones paso a paso, dos líneas de
términos/condición del uso de Docker, y ofrece un botón directo a la
página oficial de descarga. Se muestra UNA sola vez por instalación (a
menos que el usuario borre la carpeta de datos de la app), controlado
por marcar_aviso_docker_visto() en utils/paths_utils.py.

------------------------------------------------------------------------

### 456. `__init__()`

**Tipo:** Método interno · **Clase:** `DialogoDockerFaltante`

**Firma**

``` python
def __init__(self, root):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `title()`, `geometry()`,
`minsize()`, `configure()`, `transient()`, `grab_set()`, `BooleanVar()`,
`CTkScrollableFrame()`, `pack()`, `CTkLabel()`.

**Qué modifica o toca**\
`archivos/carpetas`, `red o recursos externos`, `procesos externos`,
`interfaz gráfica`.

**Parámetros** - `root`

------------------------------------------------------------------------

### 457. `_cerrar()`

**Tipo:** Función interna

**Firma**

``` python
 def _cerrar(self):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `get()`, `marcar_aviso_docker_visto()`,
`destroy()`.

**Qué modifica o toca**\
`procesos externos`.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`marcar_aviso_docker_visto()`.

------------------------------------------------------------------------

## 19. Burbuja flotante y diálogo de carga

**Ruta:** `floating_bubble.py + view/loading_dialog.py`\
**Funciones/métodos:** 15

**Dependencias que usa este módulo:** `re`, `threading`, `time`,
`customtkinter as ctk`, `pyautogui`, `pyperclip`.

### 458. `_parece_codigo_fuente()`

**Tipo:** Función interna

**Firma**

``` python
 def _parece_codigo_fuente(texto: str) -> bool:
```

**Qué hace**\
Heurística simple: llaves, palabras clave típicas de código o varios ';'
en el texto son señal suficiente de que se copió código fuente.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `texto: str`.

**Qué devuelve**\
`bool`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Normaliza texto antes de algunas comparaciones o
búsquedas. - Apoya su trabajo en `strip()`, `search()`, `count()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `texto: str`

**Nota**\
Heurística simple: llaves, palabras clave típicas de código o varios ';'
en el texto son señal suficiente de que se copió código fuente.

------------------------------------------------------------------------

### 459. `__init__()`

**Tipo:** Función interna

**Firma**

``` python
 def __init__(self, on_click_callback):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `on_click_callback`.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `Event()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros** - `on_click_callback`

------------------------------------------------------------------------

### 460. `start()`

**Tipo:** Función

**Firma**

``` python
 def start(self) -> None:
```

**Qué hace**\
Inicia un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `is_alive()`, `clear()`, `Thread()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

------------------------------------------------------------------------

### 461. `stop()`

**Tipo:** Función

**Firma**

``` python
 def stop(self) -> None:
```

**Qué hace**\
Detiene un proceso, servicio o flujo de trabajo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `_bucle_vigilancia()`,
`paste()`, `is_set()`, `sleep()`, `_parece_codigo_fuente()`,
`_mostrar_burbuja()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_bucle_vigilancia()`, `_parece_codigo_fuente()`, `_mostrar_burbuja()`.

------------------------------------------------------------------------

### 462. `_bucle_vigilancia()`

**Tipo:** Método interno · **Clase:** `ClipboardWatcher`

**Firma**

``` python
def _bucle_vigilancia(self) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se llama sobre una instancia de la clase cuando esa operación es
necesaria.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Recorre los datos y repite la parte necesaria. - Controla
errores con `try/except` en lugar de dejar que todos los fallos lleguen
al nivel superior. - Apoya su trabajo en `paste()`, `is_set()`,
`sleep()`, `_parece_codigo_fuente()`, `_mostrar_burbuja()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Funciones que usa o que están relacionadas**\
`_parece_codigo_fuente()`, `_mostrar_burbuja()`.

------------------------------------------------------------------------

### 463. `_mostrar_burbuja()`

**Tipo:** Función interna

**Firma**

``` python
 def _mostrar_burbuja(self, codigo: str) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_crear_ventana_burbuja()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `codigo: str`

**Funciones que usa o que están relacionadas**\
`_crear_ventana_burbuja()`.

------------------------------------------------------------------------

### 464. `_calcular_posicion_fija()`

**Tipo:** Función interna

**Firma**

``` python
 def _calcular_posicion_fija(self) -> tuple[int, int]:
```

**Qué hace**\
Posición fija en la esquina inferior derecha de la pantalla, lejos del
cursor para no estorbar mientras el programador trabaja.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`tuple[int, int]`.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`size()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros**

**Nota**\
Posición fija en la esquina inferior derecha de la pantalla, lejos del
cursor para no estorbar mientras el programador trabaja.

------------------------------------------------------------------------

### 465. `_crear_ventana_burbuja()`

**Tipo:** Función interna

**Firma**

``` python
 def _crear_ventana_burbuja(self, codigo: str) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `codigo: str`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_cerrar_burbuja()`, `_calcular_posicion_fija()`, `CTkToplevel()`,
`overrideredirect()`, `attributes()`, `geometry()`, `CTkFrame()`,
`pack()`, `CTkLabel()`, `CTkFont()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `codigo: str`

**Funciones que usa o que están relacionadas**\
`_cerrar_burbuja()`, `_calcular_posicion_fija()`.

------------------------------------------------------------------------

### 466. `al_hacer_clic()`

**Tipo:** Función

**Firma**

``` python
 def al_hacer_clic():
```

**Qué hace**\
Realiza la operación definida por el módulo para la entrada recibida.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`_cerrar_burbuja()`, `on_click_callback()`, `CTkButton()`, `pack()`,
`after()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`_cerrar_burbuja()`.

------------------------------------------------------------------------

### 467. `_cerrar_burbuja()`

**Tipo:** Función interna

**Firma**

``` python
 def _cerrar_burbuja(self, bubble: ctk.CTkToplevel) -> None:
```

**Qué hace**\
" view/loading_dialog.py Ventana modal simple con barra de progreso,
para operaciones que tardan (como la descarga del modelo de voz) y que
un usuario común SÍ debe poder ver -- no solo un print en una consola
que probablemente ni tiene abierta porque está corriendo el .exe.
Pensada para crearse desde el hilo PRINCIPAL (el de la ventana). Si
quien reporta el progreso corre en otro hilo (como la descarga), ese
hilo debe actualizar la barra a través de after(0, ...), nunca tocando
el widget directamente -- por eso actualizar_progreso() ya lo hace así
internamente. Soporta dos modos: - determinado: porcentaje es un int
0-100 (barra fija, con "%" visible). - indeterminado: porcentaje es None
(barra animada en bucle, útil cuando no se puede saber el avance real --
como con faster-whisper, que descarga varios archivos internamente sin
exponer un progreso total).

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `bubble: ctk.CTkToplevel`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Controla errores con `try/except` en lugar de dejar que
todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`destroy()`, `tardan()`, `PRINCIPAL()`, `hilo()`, `after()`,
`actualizar_progreso()`, `None()`.

**Qué modifica o toca**\
`interfaz gráfica`, `hilos/eventos`.

**Parámetros** - `bubble: ctk.CTkToplevel`

**Funciones que usa o que están relacionadas**\
`actualizar_progreso()`.

**Nota**\
" view/loading_dialog.py Ventana modal simple con barra de progreso,
para operaciones que tardan (como la descarga del modelo de voz) y que
un usuario común SÍ debe poder ver -- no solo un print en una consola
que probablemente ni tiene abierta porque está corriendo el .exe.
Pensada para crearse desde el hilo PRINCIPAL (el de la ventana). Si
quien reporta el progreso corre en otro hilo (como la descarga), ese
hilo debe actualizar la barra a través de after(0, ...), nunca tocando
el widget directamente -- por eso actualizar_progreso() ya lo hace así
internamente. Soporta dos modos: - determinado: porcentaje es un int
0-100 (barra fija, con "%" visible). - indeterminado: porcentaje es None
(barra animada en bucle, útil cuando no se puede saber el avance real --
como con faster-whisper, que descarga varios archivos internamente sin
exponer un progreso total).

------------------------------------------------------------------------

### 468. `__init__()`

**Tipo:** Método interno · **Clase:** `DialogoCarga`

**Firma**

``` python
def __init__(self, parent, titulo: str, mensaje_inicial: str = "Preparando..."):
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se ejecuta al crear una instancia de la clase; recibe los datos
necesarios para inicializar su estado.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Apoya su trabajo en `title()`, `geometry()`,
`resizable()`, `transient()`, `grab_set()`, `protocol()`,
`_centrar_sobre()`, `CTkLabel()`, `CTkFont()`, `pack()`.

**Qué modifica o toca**\
`interfaz gráfica`.

**Parámetros** - `parent` - `titulo: str` -
`mensaje_inicial: str = "Preparando..."`

**Funciones que usa o que están relacionadas**\
`_centrar_sobre()`.

------------------------------------------------------------------------

### 469. `_centrar_sobre()`

**Tipo:** Función interna

**Firma**

``` python
 def _centrar_sobre(self, parent) -> None:
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `parent`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Apoya su trabajo en `update_idletasks()`,
`winfo_x()`, `winfo_width()`, `winfo_y()`, `winfo_height()`,
`geometry()`.

**Qué modifica o toca**\
No se ve ningún efecto externo importante en esta función.

**Parámetros** - `parent`

------------------------------------------------------------------------

### 470. `actualizar_progreso()`

**Tipo:** Función

**Firma**

``` python
 def actualizar_progreso(self, porcentaje, mensaje: str = None) -> None:
```

**Qué hace**\
Seguro de llamar desde CUALQUIER hilo: siempre agenda la actualización
real en el hilo principal con after(0, ...). Si porcentaje es None, la
barra pasa a modo "indeterminado" (animación continua) en vez de mostrar
un valor fijo.

**Cómo se usa**\
Se usa desde otras partes del sistema pasando `porcentaje`,
`mensaje: str = None`.

**Qué devuelve**\
`None`.

**Cómo funciona** - Apoya su trabajo en `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros** - `porcentaje` - `mensaje: str = None`

**Nota**\
Seguro de llamar desde CUALQUIER hilo: siempre agenda la actualización
real en el hilo principal con after(0, ...). Si porcentaje es None, la
barra pasa a modo "indeterminado" (animación continua) en vez de mostrar
un valor fijo.

------------------------------------------------------------------------

### 471. `_aplicar()`

**Tipo:** Función interna

**Firma**

``` python
 def _aplicar():
```

**Qué hace**\
Realiza una tarea interna de apoyo al módulo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `configure()`, `start()`, `stop()`,
`after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`start()`, `stop()`.

------------------------------------------------------------------------

### 472. `cerrar()`

**Tipo:** Función

**Firma**

``` python
 def cerrar(self) -> None:
```

**Qué hace**\
También seguro de llamar desde otro hilo.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
`None`.

**Cómo funciona** - Apoya su trabajo en `after()`.

**Qué modifica o toca**\
`hilos/eventos`.

**Parámetros**

**Nota**\
También seguro de llamar desde otro hilo.

------------------------------------------------------------------------

## 20. Arranque y DPI de Windows

**Ruta:** `main.py / launcher`\
**Funciones/métodos:** 2

**Dependencias que usa este módulo:** `ctypes`, `view.app_window`,
`services.ollama_launcher`, `os`, `numpy as np`.

### 473. `_activar_dpi_awareness()`

**Tipo:** Función interna

**Firma**

``` python
 def _activar_dpi_awareness():
```

**Qué hace**\
Evita que Windows escale la ventana con un bitmap borroso en vez de
dejarnos dibujarla a resolucion nativa. Se intenta primero el modo mas
moderno y robusto (Per-Monitor V2, Windows 10 1703+); si el sistema es
mas viejo o falla, se cae a Per-Monitor V1 y despues a System DPI Aware.
Debe llamarse ANTES de importar tkinter/customtkinter.

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
El valor que produzca el flujo de la función; el código contiene más de
un camino de retorno.

**Cómo funciona** - Controla errores con `try/except` en lugar de dejar
que todos los fallos lleguen al nivel superior. - Apoya su trabajo en
`robusto()`, `SetProcessDpiAwarenessContext()`, `c_void_p()`,
`SetProcessDpiAwareness()`, `SetProcessDPIAware()`, `customtkinter()`,
`carga()`, `__init__()`.

**Qué modifica o toca**\
`procesos externos`, `interfaz gráfica`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`__init__()`.

**Nota**\
Evita que Windows escale la ventana con un bitmap borroso en vez de
dejarnos dibujarla a resolucion nativa. Se intenta primero el modo mas
moderno y robusto (Per-Monitor V2, Windows 10 1703+); si el sistema es
mas viejo o falla, se cae a Per-Monitor V1 y despues a System DPI Aware.
Debe llamarse ANTES de importar tkinter/customtkinter.

------------------------------------------------------------------------

### 474. `iniciar_app()`

**Tipo:** Función

**Firma**

``` python
 def iniciar_app():
```

**Qué hace**\
" Script de un solo uso: verifica que el perfil de voz se haya guardado
correctamente y muestra un resumen básico. Córrelo desde la raíz del
proyecto (donde están controller/ y model/).

**Cómo se usa**\
No requiere argumentos y se invoca directamente cuando el flujo necesita
esta operación.

**Qué devuelve**\
No declara un tipo de retorno; se utiliza principalmente por sus efectos
secundarios.

**Cómo funciona** - Toma decisiones según el estado o los datos
recibidos. - Apoya su trabajo en `asegurar_ollama_activo()`,
`InterfazZerai()`, `mainloop()`, `proyecto()`, `join()`, `getenv()`,
`expanduser()`, `isfile()`, `load()`, `ser()`.

**Qué modifica o toca**\
`registro por consola`, `datos NumPy`.

**Parámetros**\
Ninguno.

**Funciones que usa o que están relacionadas**\
`asegurar_ollama_activo()`.

**Nota**\
" Script de un solo uso: verifica que el perfil de voz se haya guardado
correctamente y muestra un resumen básico. Córrelo desde la raíz del
proyecto (donde están controller/ y model/).

------------------------------------------------------------------------

# 6. Flujos principales

## 6.1 Configuración y perfiles

El gestor de configuración obtiene el directorio de datos de la
aplicación, crea el directorio de perfiles cuando hace falta y guarda
cada perfil como JSON. `obtener_perfil_activo()` determina qué perfil
usar y `cargar_configuracion()` completa claves que falten usando
`DEFAULT_CONFIG`. `guardar_configuracion()` elimina la clave interna
`_perfil` antes de escribir el JSON.

## 6.2 Memoria

La memoria persistente se carga desde JSON, se modifica mediante
operaciones como `agregar_nota()` o `extraer_y_guardar()`, se limita
mediante topes de cantidad y se guarda otra vez. El orden de uso permite
podar entradas cuando se supera el máximo configurado, mientras que
algunas categorías quedan protegidas.

## 6.3 Voz

La entrada de voz mantiene un stream persistente, conserva un pequeño
preroll, captura audio y extrae una huella MFCC para compararla con el
perfil enrolado. Después ese audio pasa a faster-whisper para
convertirlo en texto. El código incluye comprobaciones de confianza,
vocabulario adicional y mitigaciones contra repeticiones o
alucinaciones. La salida usa Piper para sintetizar el texto y puede
modificar velocidad/tono antes de reproducirlo.

## 6.4 Ejecución de código

El verificador extrae bloques Markdown, normaliza el lenguaje y envía el
código a Piston mediante HTTP. El lanzador de Piston se encarga de
comprobar Docker y esperar a que el servicio responda. El resultado de
compilación/ejecución se devuelve al agente, que puede usarlo para
diagnosticar errores.

## 6.5 Chat y agente de IA

El agente central recibe el mensaje, limpia etiquetas auxiliares,
detecta intenciones directas, decide si el turno es técnico o
conversacional y selecciona el flujo correspondiente. Para tareas de
código utiliza el modelo configurado para código; para conversación
utiliza el modelo de chat. También integra memoria, archivos adjuntos,
búsquedas, herramientas del sistema y acciones directas.

## 6.6 Interfaz

La ventana principal agrupa las pestañas de chat, configuración y
programas. `ChatTab` conecta la interfaz con el agente, la voz y la
reparación de código. `GeneralTab` se encarga de perfiles y
preferencias. `ProgramsTab` gestiona los programas y sus alias. El
avatar y la burbuja flotante son componentes visuales independientes que
reaccionan al estado del sistema.

# 7. Puntos de entrada y piezas clave

-   `invocar_ia()` --- aparece en la documentación detallada; es una de
    las piezas que conectan varios subsistemas.
-   `cargar_configuracion()` --- aparece en la documentación detallada;
    es una de las piezas que conectan varios subsistemas.
-   `guardar_configuracion()` --- aparece en la documentación detallada;
    es una de las piezas que conectan varios subsistemas.
-   `extraer_y_guardar()` --- aparece en la documentación detallada; es
    una de las piezas que conectan varios subsistemas.
-   `procesar_audio()` --- aparece en la documentación detallada; es una
    de las piezas que conectan varios subsistemas.
-   `hablar()` --- aparece en la documentación detallada; es una de las
    piezas que conectan varios subsistemas.
-   `iniciar_piston()` --- aparece en la documentación detallada; es una
    de las piezas que conectan varios subsistemas.
-   `piston_ya_listo()` --- aparece en la documentación detallada; es
    una de las piezas que conectan varios subsistemas.
-   `abrir_programa()` --- aparece en la documentación detallada; es una
    de las piezas que conectan varios subsistemas.
-   `obtener_clima_actual()` --- aparece en la documentación detallada;
    es una de las piezas que conectan varios subsistemas.
-   `obtener_ubicacion_actual()` --- aparece en la documentación
    detallada; es una de las piezas que conectan varios subsistemas.
-   `extraer_codigo()` --- aparece en la documentación detallada; es una
    de las piezas que conectan varios subsistemas.
-   `verificar_codigo()` --- aparece en la documentación detallada; es
    una de las piezas que conectan varios subsistemas.
-   `iniciar_grabacion()` --- aparece en la documentación detallada; es
    una de las piezas que conectan varios subsistemas.
-   `detener_grabacion()` --- aparece en la documentación detallada; es
    una de las piezas que conectan varios subsistemas.
-   `precargar_modelo_chat()` --- aparece en la documentación detallada;
    es una de las piezas que conectan varios subsistemas.

# 8. Notas para mantenimiento

1.  Antes de cambiar una función pública, revisar sus importadores. En
    este proyecto varias funciones sirven como puente entre `view`,
    `services`, `model` y `utils`.
2.  Las funciones que escriben JSON deben conservar los nombres de las
    claves existentes; el resto del sistema depende de esas estructuras.
3.  Los cambios en voz deben revisarse junto con captura, transcripción
    y salida. Un cambio aparentemente pequeño en VAD, hotwords o preroll
    puede afectar la calidad completa del flujo.
4.  Los módulos que arrancan Ollama/Piston/Docker tienen efectos sobre
    procesos externos. Conviene probar tanto el caso normal como la
    ausencia del servicio.
5.  Las funciones de interfaz se ejecutan dentro del ciclo de eventos de
    Tk/CustomTkinter. El trabajo pesado debe mantenerse fuera del hilo
    de la interfaz cuando el diseño existente ya lo delega a un hilo.
6.  Hay nombres de funciones repetidos en algunos bloques del material
    pegado. En Python, una definición posterior en el mismo ámbito
    sustituye a la anterior; al modificar esas partes conviene confirmar
    cuál definición queda activa.
