# Plan MCP definitivo y conectores

Estado: **capacidades de control total en implementaciÃ³n** en la rama `MCPDEFINITIVO`.
El servidor/cliente MCP real queda para la siguiente fase, despuÃ©s de estabilizar las
tools y los permisos.

## Fase actual: control total local
- [x] Internet: buscar, investigar con fuentes, leer/resumir, descargar URL, imÃ¡genes.
- [x] ConversiÃ³n amplia: imÃ¡genes, audio, vÃ­deo, PDF, Office, texto, CSV/XLSX, ZIP.
- [x] Documentos: Word, Excel, PowerPoint, PDF simple y PDF con LaTeX.
- [x] PDF LaTeX con portada, investigaciÃ³n, compilaciÃ³n y ediciÃ³n iterativa.
- [x] Office en vivo por COM: PowerPoint, Word y Excel abiertos; exportar PDF.
- [x] Utilidades de archivos: duplicados, renombrar en lote, ZIP, hash, uso de disco.
- [x] MenÃº de acciones con submenÃºs y gating API/Local.
- [ ] GrabaciÃ³n de pantalla y utilidades de sistema ampliadas.
- [ ] Descarga de vÃ­deo/audio con yt-dlp desde el menÃº.
- [ ] Servidor MCP local (stdio/HTTP) con autenticaciÃ³n y auditorÃ­a.
- [ ] Cliente MCP para registrar servidores externos.

## Conectores solicitados (roadmap)
Implementar por tandas, cada uno con permisos, credenciales seguras y pruebas.

### Productividad y comunicaciÃ³n
- [ ] Correo SMTP/IMAP (leer, buscar, enviar, adjuntos).
- [ ] Calendario: ICS local, Google Calendar, Microsoft Calendar.
- [ ] Contactos.
- [ ] Recordatorios/tareas sincronizados.
- [ ] Notion.
- [ ] GitHub/GitLab (repos, issues, PRs, acciones).
- [ ] Slack.
- [ ] Discord.
- [ ] Telegram.
- [ ] WhatsApp (puente local, con advertencia de tÃ©rminos).

### Archivos y nube
- [ ] Google Drive.
- [ ] OneDrive.
- [ ] Dropbox.
- [ ] Box.
- [ ] S3/MinIO y almacenamiento compatible.
- [ ] WebDAV/FTP/SFTP.
- [ ] HTTP/API genÃ©rica con cabeceras, JSON y webhooks.
- [ ] Descargas grandes con reanudaciÃ³n y verificaciÃ³n SHA-256.
- [ ] YouTube/otros con yt-dlp (audio/vÃ­deo, subtÃ­tulos).

### AutomatizaciÃ³n y web
- [ ] Navegador con sesiÃ³n persistente y permisos por dominio.
- [ ] Rellenar formularios, descargar facturas, reservas y compras (con confirmaciÃ³n).
- [ ] Monitoreo de pÃ¡ginas/precios y alertas.
- [ ] Webhooks entrantes/salientes.
- [ ] Automatizaciones programadas (cron local).
- [ ] Macros de teclado/ratÃ³n y grabaciÃ³n de flujos.

### Media y entretenimiento
- [ ] Spotify (reproducciÃ³n, playlists).
- [ ] Reproductores locales y control de volumen.
- [ ] Smart home: Home Assistant, Philips Hue, enchufes.
- [ ] TranscripciÃ³n de audio/vÃ­deo y subtÃ­tulos.
- [ ] OCR (Tesseract) para PDFs escaneados e imÃ¡genes.

### Oficina y documentos
- [x] Word/Excel/PowerPoint/PDF.
- [x] Office en vivo (COM).
- [ ] Plantillas corporativas y estilos.
- [ ] Firma digital de PDF.
- [ ] Formularios PDF rellenables.
- [ ] Combinar correspondencia y generaciÃ³n masiva.

## Reglas de seguridad
- API activo por defecto; local avanzado desactivado por defecto.
- Permisos explÃ­citos para red, Office, escritura externa y descargas.
- Secretos en el almacÃ©n de credenciales, nunca en logs ni historial.
- Copia `.bak` antes de modificar documentos existentes.
- AuditorÃ­a de acciones con alcance, parÃ¡metros y resultado.
- El servidor MCP, cuando exista, exigirÃ¡ autenticaciÃ³n y lista blanca de tools.

## Orden recomendado
1. Estabilizar tools actuales y pruebas.
2. HTTP/API genÃ©rica y descargas grandes.
3. Correo/calendario.
4. Nube (Drive/OneDrive/Dropbox).
5. Navegador con sesiÃ³n y automatizaciones.
6. Servidor/cliente MCP y conectores restantes.


