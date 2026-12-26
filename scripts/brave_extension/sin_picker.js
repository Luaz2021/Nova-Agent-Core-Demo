// Nova (T-90): sin File System Access API en Google Flow, la web cae a la descarga normal,
// que el puente manda directa a Descargas con Page.setDownloadBehavior (accion DESCARGA_DIRECTA).
// Se BORRA (no se pone a undefined): las librerias miran 'showSaveFilePicker' in window.
for (const o of [window, typeof Window !== "undefined" ? Window.prototype : null]) {
  try {
    if (o) delete o.showSaveFilePicker;
  } catch {}
}
