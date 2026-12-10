/* Proyección (§9): ajusta el tamaño de letra para que todas las salas quepan
   en una pantalla sin scroll (hasta 10 salas; con más, letra fija y scroll) y
   gestiona el botón «Pantalla completa». */

"use strict";

var MAXIMO_SALAS_SIN_SCROLL = 10;
var LETRA_MINIMA = 1.0; // en vh
var LETRA_MAXIMA = 4.5; // en vh
var LETRA_CON_SCROLL = 2.2; // en vh
var ANCHO_TABLA = 0.94; // fracción del ancho de la ventana; el mismo 94vw de proyeccion.css

/* Cabe si no hace falta scroll vertical ni horizontal y la tabla no se sale
   de su ancho (los nombres no se parten: si no caben, la tabla crecería hacia
   el margen derecho). */
function cabe() {
  var raiz = document.documentElement;
  var tabla = document.querySelector(".proy-tabla");
  var anchoTabla = tabla ? tabla.getBoundingClientRect().width : 0;
  return (
    raiz.scrollHeight <= window.innerHeight &&
    raiz.scrollWidth <= window.innerWidth &&
    anchoTabla <= window.innerWidth * ANCHO_TABLA + 1
  );
}

/* Búsqueda binaria del mayor tamaño de letra que cabe en la ventana. */
function ajustarLetra() {
  var salas = parseInt(document.body.dataset.salas, 10) || 0;
  var estilo = document.body.style;
  if (salas > MAXIMO_SALAS_SIN_SCROLL) {
    estilo.setProperty("--letra", LETRA_CON_SCROLL + "vh");
    return;
  }
  var bajo = LETRA_MINIMA;
  var alto = LETRA_MAXIMA;
  for (var paso = 0; paso < 12; paso++) {
    var medio = (bajo + alto) / 2;
    estilo.setProperty("--letra", medio + "vh");
    if (cabe()) {
      bajo = medio;
    } else {
      alto = medio;
    }
  }
  estilo.setProperty("--letra", bajo + "vh");
}

function activarPantallaCompleta() {
  var boton = document.getElementById("pantalla-completa");
  boton.addEventListener("click", function () {
    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else if (document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen();
    }
  });
  document.addEventListener("fullscreenchange", function () {
    document.body.classList.toggle("en-pantalla-completa", !!document.fullscreenElement);
    ajustarLetra();
  });
}

document.addEventListener("DOMContentLoaded", function () {
  activarPantallaCompleta();
  ajustarLetra();
  window.addEventListener("resize", ajustarLetra);
});
