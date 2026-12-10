/* JavaScript de la interfaz (arquitectura §3): solo gestiona clics y
   confirmaciones y envía formularios. Ninguna regla del torneo vive aquí:
   todo lo comprueba el servidor. */

"use strict";

/* Confirmación antes de enviar: <form data-confirmar="¿Seguro…?">, o en un
   botón concreto <button data-confirmar="…"> (p. ej. uno con form="…"). */
function activarConfirmaciones() {
  document.querySelectorAll("form[data-confirmar]").forEach(function (form) {
    form.addEventListener("submit", function (evento) {
      if (!window.confirm(form.dataset.confirmar)) {
        evento.preventDefault();
      }
    });
  });
  document.querySelectorAll("button[data-confirmar]").forEach(function (boton) {
    boton.addEventListener("click", function (evento) {
      if (!window.confirm(boton.dataset.confirmar)) {
        evento.preventDefault();
      }
    });
  });
}

/* Datos sin guardar: <form data-avisar-cambios> (data-avisar-cambios="pendiente"
   si ya empieza con datos sin guardar). Al enviar uno de ellos, si otro tiene
   cambios, se pide confirmación; al salir de la página con cambios, el navegador
   avisa (no cuando lo que se envía es el propio formulario cambiado). */
function activarAvisoCambios() {
  var formularios = Array.prototype.slice.call(
    document.querySelectorAll("form[data-avisar-cambios]")
  );
  if (!formularios.length) {
    return;
  }
  var cambiados = formularios.filter(function (form) {
    return form.dataset.avisarCambios === "pendiente";
  });
  var enviando = false;

  function marcar(form) {
    if (cambiados.indexOf(form) < 0) {
      cambiados.push(form);
    }
  }

  formularios.forEach(function (form) {
    form.addEventListener("input", function () {
      marcar(form);
    });
    form.addEventListener("change", function () {
      marcar(form);
    });
    form.addEventListener("submit", function (evento) {
      if (evento.defaultPrevented) {
        return;
      }
      var otros = cambiados.filter(function (otro) {
        return otro !== form;
      });
      if (
        otros.length &&
        !window.confirm(
          "Hay datos sin guardar en otras salas. Si continúas, se perderán. " +
            "¿Enviar este formulario de todos modos?"
        )
      ) {
        evento.preventDefault();
        return;
      }
      enviando = true;
    });
  });

  window.addEventListener("beforeunload", function (evento) {
    if (enviando || !cambiados.length) {
      return;
    }
    evento.preventDefault();
    evento.returnValue = "";
  });
}

/* Intercambio por clic (§4.10): clic en un equipo (o juez) y clic en otro.
   Cada ficha lleva data-intercambio="equipos|jueces" y data-id. Al elegir la
   segunda se rellena el formulario oculto #form-intercambio-<grupo> y se envía. */
function activarIntercambios() {
  var seleccion = null;

  function limpiar() {
    if (seleccion) {
      seleccion.classList.remove("seleccionada");
    }
    seleccion = null;
  }

  document.querySelectorAll("[data-intercambio]").forEach(function (ficha) {
    ficha.addEventListener("click", function () {
      if (seleccion === ficha) {
        limpiar();
        return;
      }
      if (!seleccion || seleccion.dataset.intercambio !== ficha.dataset.intercambio) {
        limpiar();
        seleccion = ficha;
        ficha.classList.add("seleccionada");
        return;
      }
      var form = document.getElementById("form-intercambio-" + ficha.dataset.intercambio);
      form.elements.a.value = seleccion.dataset.id;
      form.elements.b.value = ficha.dataset.id;
      ficha.classList.add("seleccionada");
      form.submit();
    });
  });

  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape") {
      limpiar();
    }
  });
}

/* Iron (§6.1): casilla «ausente» de cada orador. Solo cambia lo que se ve;
   el servidor decide (pone los puntos de ausencia y exige los dos discursos).
   - Orador marcado: su casilla de puntos muestra los puntos de ausencia y no
     se edita (lo escrito antes vuelve si se desmarca).
   - Compañero de un ausente: se le abre la casilla del 2.º discurso. */
function activarIron() {
  function pintar(grupo) {
    [1, 2].forEach(function (fila) {
      var otra = fila === 1 ? 2 : 1;
      var marcada = document.getElementById("ausente-" + grupo + "-" + fila).checked;
      var otraMarcada = document.getElementById("ausente-" + grupo + "-" + otra).checked;
      var puntos = document.getElementById("puntos-" + grupo + "-" + fila);
      if (marcada && !puntos.readOnly) {
        puntos.dataset.anterior = puntos.value;
        puntos.value = puntos.dataset.puntosAusencia;
        puntos.readOnly = true;
      } else if (!marcada && puntos.readOnly) {
        puntos.value = puntos.dataset.anterior || "";
        puntos.readOnly = false;
      }
      document.getElementById("segundo-" + grupo + "-" + fila).hidden = marcada || !otraMarcada;
    });
  }

  document.querySelectorAll("input[data-ausente]").forEach(function (casilla) {
    casilla.addEventListener("change", function () {
      pintar(casilla.dataset.ausente);
    });
  });
}

/* Oradores de un equipo en resultados (§6.1, decisión U10): si se elige en un
   desplegable el orador que ya estaba en el otro, se intercambian (el otro
   recibe el que había antes en este). Si este estaba vacío, el otro pasa al
   primer orador del equipo que no esté elegido. Solo ahorra clics: que los
   dos sean distintos lo comprueba el servidor (C12). */
function activarParejaOradores() {
  document.querySelectorAll("select[data-orador-de]").forEach(function (lista) {
    lista.dataset.anterior = lista.value;
    lista.addEventListener("change", function () {
      var otro = document.querySelector(
        "select[data-orador-de='" + lista.dataset.oradorDe + "']" +
          "[data-orden='" + (lista.dataset.orden === "1" ? "2" : "1") + "']"
      );
      if (otro && lista.value && otro.value === lista.value) {
        var sustituto = lista.dataset.anterior;
        if (!sustituto || sustituto === lista.value) {
          var libre = Array.prototype.find.call(otro.options, function (opcion) {
            return opcion.value && opcion.value !== lista.value && !opcion.dataset.sustituido;
          });
          sustituto = libre ? libre.value : "";
        }
        otro.value = sustituto;
        otro.dataset.anterior = otro.value;
      }
      lista.dataset.anterior = lista.value;
    });
  });
}

/* Desplegables que envían su formulario al cambiar (nombre de sala). */
function activarAutoenvios() {
  document.querySelectorAll("select[data-autoenviar]").forEach(function (lista) {
    lista.addEventListener("change", function () {
      lista.form.submit();
    });
  });
}

/* Horarios por ronda (§2): al cambiar el número de clasificatorias se
   muestran tantas casillas como rondas, conservando lo ya escrito. */
function activarHorarios() {
  var numero = document.querySelector("[data-horarios]");
  if (!numero) {
    return;
  }
  var contenedor = document.getElementById(numero.dataset.horarios);

  function pintar() {
    var rondas = parseInt(numero.value, 10);
    if (!(rondas >= 1 && rondas <= 30)) {
      return;
    }
    var escritos = {};
    contenedor.querySelectorAll("input").forEach(function (casilla) {
      escritos[casilla.name] = casilla.value;
    });
    contenedor.innerHTML = "";
    for (var r = 1; r <= rondas; r++) {
      var nombre = "horario_" + r;
      var campo = document.createElement("div");
      campo.className = "campo";
      var etiqueta = document.createElement("label");
      etiqueta.htmlFor = nombre;
      etiqueta.textContent = "Ronda " + r;
      var casilla = document.createElement("input");
      casilla.type = "text";
      casilla.name = nombre;
      casilla.id = nombre;
      casilla.placeholder = "p. ej. 14:00–16:00";
      casilla.value = escritos[nombre] || "";
      campo.appendChild(etiqueta);
      campo.appendChild(casilla);
      contenedor.appendChild(campo);
    }
  }

  numero.addEventListener("input", pintar);
}

/* «Nuevo torneo»: enseña solo el bloque del origen de participantes elegido. */
function activarOrigen() {
  var opciones = document.querySelectorAll("input[name='origen']");
  if (!opciones.length) {
    return;
  }
  function pintar() {
    opciones.forEach(function (opcion) {
      var bloque = document.getElementById("origen-" + opcion.value);
      if (bloque) {
        bloque.hidden = !opcion.checked;
      }
    });
  }
  opciones.forEach(function (opcion) {
    opcion.addEventListener("change", pintar);
  });
  pintar();
}

document.addEventListener("DOMContentLoaded", function () {
  activarConfirmaciones();
  activarAvisoCambios();
  activarIntercambios();
  activarIron();
  activarParejaOradores();
  activarAutoenvios();
  activarHorarios();
  activarOrigen();
});
