# encoding: utf-8
"""Reglas de importes R1-R8 e Índice opción B (07-12-2026). Todo con datos INVENTADOS y la red cortada.

Primera parte (rápida, sin importar la web): cada regla de reglas_importes.py, por el código de PLACE y por el título.
Segunda parte (importa la web: proceso pesado, de uno en uno): un municipio y una entidad inventados con un contrato
de cada caso, y se comprueba
  1. la ficha: Contratos, Empresas únicas e Importe total sin R1/R2/R3/R5, bloques aparte con su nota, «Varias
     empresas» (R4) y la etiqueta «prórroga» (R6);
  2. los rankings, el buscador (_totales_ficha), la portada (_db_municipios_ligeros) y el índice de empresas;
  3. que lo GUARDADO no cambia y que una ficha leída con las reglas se guarda entera y sin las marcas de lectura;
  4. _entry_to_contratos: guarda los códigos de PLACE y reparte por lotes cuando se sabe (R4);
  5. _aplicar_tipos_place: rellena los códigos en lo ya guardado con el fichero, una sola vez;
  6. la ficha de entidad (número e importe guardados en la tabla, y los bloques);
  7. el Índice de Transparencia (opción B): solo quita los repetidos con otro enlace (R5).

    python backend/prueba_reglas_importes.py
"""
import gzip
import json
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import reglas_importes as R  # noqa: E402

MUNI, PROV = "Villaregla de Prueba", "soria"
NIF_UNO, NIF_DOS, NIF_TRES, NIF_PROM, NIF_CONC = "B00000011", "B00000022", "B00000033", "B00000044", "A00000055"
NIF_ELEC = "A00000088"
NIF_LOTE = "A00000099"


def contrato(n, empresa, nif, importe, titulo, fecha="2024-03-01", **extra):
    c = {"titulo": titulo, "organo": "Ayuntamiento de Villaregla", "empresa": empresa, "nif": nif,
         "importe": f"{importe:,.2f}", "importe_num": float(importe), "importe_tipo": "adjudicado",
         "estado": "RES", "resultado_code": "8", "licitacion_id": f"EXP-{n}",
         "url": f"https://ejemplo.invalid/detalle?idEvl=INV{n}", "fuente": "PLACE", "directivo": "", "cargo": "",
         "fecha": fecha}
    c.update(extra)
    return c


# ─── Primera parte: las reglas, una a una ────────────────────────────────────────────────────────────────────────────
class R1VentasCesiones(unittest.TestCase):
    def test_por_codigo(self):
        self.assertTrue(R.es_venta_cesion({"tipo_place": "50", "titulo": "Lo que sea"}))
        self.assertFalse(R.es_venta_cesion({"tipo_place": "2", "titulo": "Enajenación de la parcela 3"}),
                         "un servicio no es una venta aunque el título lo parezca")

    def test_compras_y_alquileres_como_inquilina_suman(self):
        for t in ("Adquisición de 12 viviendas inventadas para alquiler social",
                  "Contrato de compra del edificio inventado de la calle Mayor",
                  "Arrendamiento de un inmueble inventado para oficinas municipales",
                  "Arrendamiento de un solar inventado para aparcamiento público"):
            self.assertFalse(R.es_venta_cesion({"tipo_place": "50", "titulo": t}), t)
        for t in ("Enajenación por compraventa de la parcela inventada", "Arrendamiento de bienes patrimoniales inventados",
                  "Arrendamiento de la finca rústica inventada para la instalación de una planta solar"):
            self.assertTrue(R.es_venta_cesion({"tipo_place": "50", "titulo": t}), t)

    def test_por_titulo(self):
        for t in ("Enajenación de la parcela inventada P-3", "Venta de solar municipal inventado",
                  "Contrato de cesión onerosa del local inventado", "Constitución de derecho de superficie sobre parcela",
                  "Expediente de concesión demanial del quiosco inventado", "Alienació de la finca inventada"):
            self.assertTrue(R.es_venta_cesion({"titulo": t}), t)
        for t in ("Servicio de asesoramiento para la enajenación de parcelas", "Suministro de mobiliario",
                  "Servicio de venta de entradas del auditorio inventado"):
            self.assertFalse(R.es_venta_cesion({"titulo": t}), t)

    def test_venta_de_entradas_billetes_o_abonos_es_un_servicio(self):
        for t in ("Venta de entradas mediante gestión multicanal del municipio inventado",
                  "Venta de billetes del autobús urbano inventado", "Venta de abonos de la piscina inventada",
                  "Venda d'entrades del teatre inventat", "Contrato de venta de localidades del auditorio inventado"):
            self.assertFalse(R.es_venta_cesion({"titulo": t}), t)
            self.assertFalse(R.es_venta_cesion({"titulo": t, "tipo_place": "50"}), t + " (con código 50)")
        self.assertTrue(R.es_venta_cesion({"titulo": "Venta de la parcela inventada junto a la taquilla de entradas"}))
        self.assertTrue(R.es_venta_cesion({"tipo_place": "50", "titulo": "Autorización para la explotación del quiosco "
                                           "inventado de la playa y venta de tickets"}),
                        "una autorización demanial que de paso vende entradas sigue en R1")


class R2TechosAcuerdoMarco(unittest.TestCase):
    def test_por_codigo(self):
        self.assertTrue(R.es_techo_acuerdo_marco({"sistema_place": "1"}))
        self.assertTrue(R.es_techo_acuerdo_marco({"sistema_place": "2"}))
        for s in ("0", "3", "4"):
            self.assertFalse(R.es_techo_acuerdo_marco({"sistema_place": s, "titulo": "Acuerdo marco inventado"}), s)

    def test_contrato_de_la_entidad_dentro_de_un_acuerdo_ajeno_suma(self):
        """Revisión a mano del 07-12-2026: en la PSCP y en Navarra, sin códigos, son contratos de la entidad."""
        for t in ("Acord marc inventat de subministrament de gas natural amb destinació a les entitats locals (Exp. 2021.04)",
                  "Contractació de la pòlissa inventada mitjançant Acord marc de l'ACM (exp. 2022.06)",
                  "Servei inventat de redacció del projecte mitjançant l'Acord marc de serveis",
                  "Acord marc inventat de subministrament de maquinària amb destinació a les entitats locals de Catalunya",
                  "asfaltado inventado - acuerdo marco 2021 lote 1 encargo 2 obras de rehabilitación",
                  "1a Pròrroga serveis inventats d'assegurances - Acord marc ACM (Exp. 2020.01)",
                  "Contractació de llicències inventades per 3 anys - Acord marc Localret",
                  "Acord marc amb l'ACM per al subministrament de vehicles inventats",
                  "Manteniment correctiu inventat no inclòs a l'acord marc dels elevadors",
                  "Acord marc subministrament de sistemes inventats (Exp. 2019.08)",
                  "Servei inventat de reparació de carrosses i certificat d'homologació dels vehicles",
                  "Contracte bassat en acord marc per al subministrament inventat",
                  "Acord marc de serveis inventats amb destinació als ens locals",
                  "finalización inventada del pavimento de la glorieta - acuerdo marco 2021 para obras",
                  "Lote 2 ampliación inventada de acera Acuerdo Marco 2024-2026"):
            self.assertFalse(R.es_techo_acuerdo_marco({"titulo": t}), t)

    def test_por_titulo(self):
        self.assertTrue(R.es_techo_acuerdo_marco({"titulo": "Acuerdo marco para el suministro inventado"}))
        self.assertTrue(R.es_techo_acuerdo_marco({"titulo": "Homologación de proveedores inventada"}))
        self.assertTrue(R.es_techo_acuerdo_marco({"titulo": "Sistema dinámico de adquisición de material inventado"}))
        for t in ("502/2024 Acord Marc de subministrament inventat", "40-010/24 - ACUERDO MARCO 2024-2026 PARA OBRAS INVENTADAS",
                  "Contrato de acuerdo marco para el servicio inventado",
                  "ACORD MARC PER A L'HOMOLOGACIÓ DE PROVEÏDORS DEL SERVEI INVENTAT"):
            self.assertTrue(R.es_techo_acuerdo_marco({"titulo": t}), t)
        for t in ("Contrato basado en el acuerdo marco inventado", "Contracte basat en l'acord marc inventat",
                  "Lote derivado de la homologación inventada", "Suministro en base al acuerdo marco inventado",
                  "Servicio de limpieza inventado"):
            self.assertFalse(R.es_techo_acuerdo_marco({"titulo": t}), t)


class R3Concesiones(unittest.TestCase):
    def test_facturacion(self):
        c = {"tipo_place": "22", "importe_num": 10_000_000, "valor_estimado_num": 10_000_000}
        self.assertTrue(R.es_concesion_facturacion(c))
        self.assertTrue(R.es_concesion_facturacion(dict(c, importe_num=9_950_000)), "dentro del 1 %")
        self.assertTrue(R.es_concesion_facturacion(dict(c, presupuesto_licitacion_num=10_000_000)))

    def test_canon_que_paga_el_ayuntamiento(self):
        c = {"tipo_place": "22", "importe_num": 1_000_000, "valor_estimado_num": 3_000_000,
             "presupuesto_licitacion_num": 1_000_000}
        self.assertFalse(R.es_concesion_facturacion(c))
        self.assertFalse(R.es_concesion_facturacion({"tipo_place": "22", "importe_num": 10_000_000,
                                                     "valor_estimado_num": 10_000_000,
                                                     "presupuesto_licitacion_num": 2_000_000}),
                         "con un presupuesto distinto, lo paga el ayuntamiento")

    def test_solo_concesiones(self):
        self.assertFalse(R.es_concesion_facturacion({"tipo_place": "2", "importe_num": 5, "valor_estimado_num": 5}))
        self.assertFalse(R.es_concesion_facturacion({"importe_num": 5, "valor_estimado_num": 5}))


class R4VariasEmpresas(unittest.TestCase):
    def test(self):
        self.assertEqual(R.varias_sin_reparto({"n_adjudicatarios": 3, "importe_tipo": "presupuesto"}), 3)
        self.assertEqual(R.varias_sin_reparto({"n_adjudicatarios": 3, "importe_tipo": "adjudicado"}), 0)
        self.assertEqual(R.varias_sin_reparto({"n_adjudicatarios": 3, "importe_tipo": "presupuesto_lotes"}), 0)
        self.assertEqual(R.varias_sin_reparto({"n_adjudicatarios": 1, "importe_tipo": "presupuesto"}), 0)

    def test_copia_y_restaurar(self):
        c = contrato(1, "EMPRESA INVENTADA TRES SL", NIF_TRES, 900_000, "Obra inventada en tres lotes",
                     importe_tipo="presupuesto", n_adjudicatarios=3, directivo="PERSONA INVENTADA", cargo="Adm.")
        p = R.separar([c])
        x = p["contratos"][0]
        self.assertEqual((x["empresa"], x["nif"], x["directivo"]), (R.VARIAS_EMPRESAS, "", ""))
        self.assertEqual(c["empresa"], "EMPRESA INVENTADA TRES SL", "lo recibido no cambia")
        self.assertEqual(R.restaurar(x), c)


class R5Repetidos(unittest.TestCase):
    def test_mismo_contrato_otro_enlace(self):
        a = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 100_000, "Servicio inventado de jardinería", "2024-01-10")
        b = dict(a, url="https://ejemplo.invalid/detalle?idEvl=OTRO1")                     # mismo expediente
        c = dict(a, url="https://ejemplo.invalid/detalle?idEvl=OTRO2", fecha="2023-01-10",
                 licitacion_id="EXP-2023")   # otro año y otro expediente: es otro contrato
        p = R.separar([b, c, a])
        self.assertEqual(len(p[R.REPETIDOS_OTRO_ENLACE]), 1)
        self.assertEqual(len(p["contratos"]), 2)
        self.assertIs(p[R.REPETIDOS_OTRO_ENLACE][0], a, "misma fecha: se queda el primero de la ficha (b)")
        a2 = dict(a, fecha="")
        p = R.separar([a2, b])
        self.assertIs(p[R.REPETIDOS_OTRO_ENLACE][0], a2, "el que no tiene fecha va detrás del que la tiene")

    def test_expedientes_distintos_no(self):
        """Basados de un acuerdo marco para varias entidades: mismo día, título e importe, un expediente cada uno."""
        base = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 151_272, "Contrato basado inventado de telecomunicaciones")
        cs = [dict(base, licitacion_id=f"0000{i}/2022", url=f"https://ejemplo.invalid/b{i}") for i in range(5)]
        self.assertEqual(len(R.separar(cs)[R.REPETIDOS_OTRO_ENLACE]), 0)

    def test_fases_del_mismo_expediente_si(self):
        base = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 335_717, "88/21 Mantenimiento inventado de la sede electrónica")
        a = dict(base, licitacion_id="88/21 G629 Fase 1", url="https://ejemplo.invalid/f1", fuente="PSCP")
        b = dict(base, licitacion_id="88/21 G629 Fase 2", url="https://ejemplo.invalid/f2", fuente="PSCP")
        self.assertEqual(R.separar([a, b])[R.REPETIDOS_OTRO_ENLACE], [b])

    def test_sin_expediente_vale_la_fecha(self):
        a = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 5_000, "Servicio inventado sin expediente", "2024-05-05")
        b = dict(a, licitacion_id="", url="https://ejemplo.invalid/sin")
        c = dict(b, fecha="2024-06-06", url="https://ejemplo.invalid/otra-fecha")
        self.assertEqual(R.separar([a, b, c])[R.REPETIDOS_OTRO_ENLACE], [b])

    def test_navarra_el_codigo_no_es_expediente(self):
        a = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 58_000, "Redacción inventada de proyecto", "2024-01-18",
                     fuente="NAVARRA", licitacion_id="9999")
        b = dict(a, url="https://ejemplo.invalid/nav-b")                         # misma fecha: repetido
        c = dict(a, url="https://ejemplo.invalid/nav-c", fecha="2025-01-18")    # otro año: otro contrato
        self.assertEqual(R.separar([a, b, c])[R.REPETIDOS_OTRO_ENLACE], [b])

    def test_lotes_de_la_misma_licitacion_no(self):
        a = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 100_000, "Servicio inventado por lotes")
        b = dict(a, url=a["url"] + "#adj-" + NIF_UNO)
        self.assertEqual(len(R.separar([a, b])[R.REPETIDOS_OTRO_ENLACE]), 0)

    def test_distinto_importe_o_empresa_no(self):
        a = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 100_000, "Servicio inventado de jardinería")
        b = dict(a, url="https://ejemplo.invalid/x", importe_num=100_000.01)
        c = dict(a, url="https://ejemplo.invalid/y", nif=NIF_DOS, empresa="EMPRESA INVENTADA DOS SA")
        self.assertEqual(len(R.separar([a, b, c])[R.REPETIDOS_OTRO_ENLACE]), 0)


class R6Prorrogas(unittest.TestCase):
    def test(self):
        self.assertTrue(R.es_prorroga({"titulo": "Prórroga del servicio inventado de limpieza"}))
        self.assertTrue(R.es_prorroga({"titulo": "Servicio inventado", "licitacion_id": "2023/0457 PRO 1"}))
        self.assertTrue(R.es_prorroga({"titulo": "Pròrroga del contracte inventat"}))
        self.assertFalse(R.es_prorroga({"titulo": "Servicio inventado", "licitacion_id": "PRO2023-0001"}))
        self.assertFalse(R.es_prorroga({"titulo": "Servicio de promoción turística inventada"}))

    def test_suma_y_lleva_etiqueta(self):
        c = contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 60_000, "Prórroga del servicio inventado de limpieza")
        p = R.separar([c])
        self.assertTrue(p["contratos"][0][R.CLAVE_PRORROGA])
        self.assertEqual(R.restaurar(p["contratos"][0]), c)


class R7AdhesionesCentrales(unittest.TestCase):
    def adh(self, titulo, importe_tipo="presupuesto", importe=62_000_000, **extra):
        return dict({"titulo": titulo, "importe_tipo": importe_tipo, "importe_num": importe}, **extra)

    def test_adhesion_con_el_presupuesto_del_contrato_entero(self):
        for t in ("Adhesión al contrato derivado del acuerdo marco inventado de electricidad de la federación",
                  "Adhesió al contracte derivat de l'Acord Marc inventat de subministrament d'electricitat",
                  "Adhesión al Acuerdo Marco de la Central de Compras de la Diputación inventada",
                  "Adhesión a la central de compras de la Diputación inventada - suministro eléctrico"):
            self.assertTrue(R.es_adhesion_central(self.adh(t)), t)
            self.assertEqual(R.bloque_aparte(self.adh(t, tipo_place="1", sistema_place="3")), R.ADHESIONES_CENTRALES, t)

    def test_lo_que_sigue_sumando(self):
        casos = [
            self.adh("Adhesión específica del Ayuntamiento inventado al acuerdo marco de suministro eléctrico"),
            self.adh("Adhesión al acuerdo marco inventado de suministro eléctrico", importe_tipo="adjudicado"),
            self.adh("Adhesión al acuerdo marco inventado de suministro eléctrico", importe=0),
            self.adh("Contratación de una campaña inventada de adhesión de comercios"),
            self.adh("Servicio inventado de reprografía, pudiéndose adherir los organismos autónomos"),
            self.adh("Contrato basado en el acuerdo marco inventado de la central de compras"),
        ]
        for c in casos:
            self.assertFalse(R.es_adhesion_central(c), c["titulo"])

    def test_techo_de_r2_va_antes(self):
        c = self.adh("Adhesión al acuerdo marco inventado", sistema_place="1")
        self.assertEqual(R.bloque_aparte(c), R.TECHOS_ACUERDO_MARCO)

    def test_separar_y_no_suma(self):
        c = contrato(1, "ELECTRICA INVENTADA SA", NIF_ELEC, 62_000_000,
                     "Adhesión al contrato derivado del acuerdo marco inventado de electricidad de la federación",
                     importe_tipo="presupuesto", n_adjudicatarios=2, tipo_place="1", sistema_place="3")
        p = R.separar([c])
        self.assertEqual(p[R.ADHESIONES_CENTRALES], [c])
        self.assertEqual(p["contratos"], [])
        self.assertEqual(R.suma(c), 0.0)


class R8LotesDeUnaAdhesion(unittest.TestCase):
    TITULO = "Adhesión al contrato derivado del acuerdo marco inventado de energía eléctrica"

    def lote(self, exp, importe=700_000.0, fecha="2024-02-05", n=None):
        n = n or exp
        return contrato(n, "ELECTRICA INVENTADA SA", NIF_LOTE, importe, self.TITULO, fecha, importe_tipo="presupuesto",
                        licitacion_id=exp)

    def test_mismo_importe_en_todos_los_lotes_cuenta_una_vez(self):
        cs = [self.lote("CO-1-Lot 4"), self.lote("CO-1-Lot 3"), self.lote("CO-1-Lot 2"), self.lote("CO-1")]
        p = R.separar(cs)
        self.assertEqual(p["contratos"], [cs[0]], "el primero de la ficha (a igual fecha) suma")
        self.assertEqual(p[R.LOTES_IMPORTE_REPETIDO], cs[1:])
        self.assertEqual(p[R.ADHESIONES_CENTRALES], [])
        self.assertEqual(p[R.REPETIDOS_OTRO_ENLACE], [])

    def test_el_mas_antiguo_manda(self):
        cs = [self.lote("CO-2-Lot 2", fecha="2024-03-01"), self.lote("CO-2-Lot 1", fecha="2024-01-01")]
        p = R.separar(cs)
        self.assertEqual(p["contratos"], [cs[1]])
        self.assertEqual(p[R.LOTES_IMPORTE_REPETIDO], [cs[0]])

    def test_lo_que_sigue_en_r7(self):
        sin_lote = [self.lote("CO-3", n="CO-3a"), self.lote("CO-3", n="CO-3b")]     # dos registros, ningún lote
        distinto = [self.lote("CO-4-Lot 1"), self.lote("CO-4-Lot 2", importe=650_000.0)]
        solo = [self.lote("CO-5-Lot 1")]
        for cs in (sin_lote, distinto, solo):
            p = R.separar(cs)
            self.assertEqual(p[R.ADHESIONES_CENTRALES], cs, [c["licitacion_id"] for c in cs])
            self.assertEqual(p[R.LOTES_IMPORTE_REPETIDO], [])

    def test_solo_adhesiones(self):
        cs = [contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 50_000, "Servicio inventado", licitacion_id=e)
              for e in ("CO-6-Lot 1", "CO-6-Lot 2")]
        p = R.separar(cs)
        self.assertEqual(p["contratos"], cs, "los lotes de un contrato normal suman todos")
        self.assertEqual(p[R.LOTES_IMPORTE_REPETIDO], [])


class IndiceOpcionB(unittest.TestCase):
    def test_solo_quita_los_repetidos(self):
        leida = R.separar(CONTRATOS)
        cs = R.contratos_indice(leida)
        self.assertEqual(len(cs), len(CONTRATOS) - 1, "todo menos el repetido con otro enlace (R5)")
        self.assertNotIn(leida[R.REPETIDOS_OTRO_ENLACE][0], cs)
        self.assertIn("EMPRESA INVENTADA TRES SL", [c["empresa"] for c in cs], "R4 no borra la empresa")
        self.assertNotIn(R.VARIAS_EMPRESAS, [c["empresa"] for c in cs])
        for c in cs:
            for k in R.CLAVES_DE_LECTURA:
                self.assertNotIn(k, c)


# ─── Segunda parte: la web ───────────────────────────────────────────────────────────────────────────────────────────
CONTRATOS = [
    # suman
    contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 100_000, "Servicio inventado de jardinería", "2024-01-10",
             tipo_place="2", sistema_place="0"),
    contrato(2, "EMPRESA INVENTADA DOS SA", NIF_DOS, 40_000, "Contrato basado en el acuerdo marco inventado de papel",
             tipo_place="1", sistema_place="3"),
    contrato(3, "EMPRESA INVENTADA DOS SA", NIF_DOS, 20_000, "Lote derivado de la homologación inventada"),
    contrato(4, "CONCESIONARIA INVENTADA SA", NIF_CONC, 1_000_000, "Concesión inventada de limpieza con canon",
             tipo_place="22", valor_estimado_num=3_000_000, presupuesto_licitacion_num=1_000_000),
    contrato(5, "EMPRESA INVENTADA TRES SL", NIF_TRES, 900_000, "Obra inventada en tres lotes",
             importe_tipo="presupuesto", n_adjudicatarios=3, tipo_place="3", sistema_place="0"),       # R4
    contrato(6, "EMPRESA INVENTADA UNO SL", NIF_UNO, 100_000, "Servicio inventado de jardinería", "2023-01-10",
             tipo_place="2"),                                                                            # otro año
    contrato(7, "EMPRESA INVENTADA UNO SL", NIF_UNO, 60_000, "Prórroga del servicio inventado de limpieza"),  # R6
    # no suman
    contrato(8, "PROMOTORA INVENTADA SL", NIF_PROM, 2_000_000, "Enajenación de la parcela inventada P-3",
             tipo_place="50"),                                                                           # R1
    contrato(9, "PROMOTORA INVENTADA SL", NIF_PROM, 500_000, "Venta de solar municipal inventado"),     # R1 título
    contrato(10, "EMPRESA INVENTADA DOS SA", NIF_DOS, 5_000_000, "Acuerdo marco inventado de suministro de papel",
             tipo_place="1", sistema_place="1"),                                                         # R2
    contrato(11, "EMPRESA INVENTADA DOS SA", NIF_DOS, 300_000, "Homologación de proveedores inventados"),  # R2 título
    contrato(12, "CONCESIONARIA INVENTADA SA", NIF_CONC, 10_000_000, "Concesión inventada del aparcamiento",
             tipo_place="22", valor_estimado_num=10_000_000),                                            # R3
    dict(contrato(1, "EMPRESA INVENTADA UNO SL", NIF_UNO, 100_000, "Servicio inventado de jardinería", "2024-01-10",
                  tipo_place="2", sistema_place="0"),
         url="https://ejemplo.invalid/detalle?idEvl=INV1-OTRO"),                                        # R5
    contrato(13, "ELECTRICA INVENTADA SA", NIF_ELEC, 62_000_000,
             "Adhesión al contrato derivado del acuerdo marco inventado de electricidad de la federación",
             importe_tipo="presupuesto", n_adjudicatarios=2, tipo_place="1", sistema_place="3"),          # R7
] + [contrato(n, "ELECTRICA INVENTADA SA", NIF_LOTE, 500_000,
              "Adhesión a la central de compras inventada para el suministro de gas", "2024-02-05",
              importe_tipo="presupuesto", licitacion_id=exp)
     for n, exp in ((14, "EXP-14"), (15, "EXP-14-Lot 2"), (16, "EXP-14-Lot 3"))]                         # R8
SUMAN = 100_000 + 40_000 + 20_000 + 1_000_000 + 900_000 + 100_000 + 60_000 + 500_000
N_SUMAN = 8
BLOQUES = {"Ingresos del ayuntamiento por ventas y cesiones": ("Enajenación de la parcela inventada P-3",
                                                              "Venta de solar municipal inventado"),
           "Acuerdos marco y sistemas dinámicos: techo de gasto": ("Acuerdo marco inventado de suministro de papel",
                                                                   "Homologación de proveedores inventados"),
           "Concesiones: facturación prevista del concesionario": ("Concesión inventada del aparcamiento",),
           "Adhesiones a contratos de centrales de compras": ("Adhesión al contrato derivado del acuerdo marco inventado",)}

app = None


def _app():
    global app
    if app is None:
        os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="reglas_importes_"), HTTP_PROXY="http://127.0.0.1:9",
                          HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
        import app as _a
        app = _a
        guardar_inventado()
    return app


def guardar_inventado(contratos=CONTRATOS, muni=MUNI):
    datos = {"municipio": muni, "provincia": PROV, "contratos": [json.loads(json.dumps(c)) for c in contratos],
             "total_contratos": len(contratos), "timestamp": time.time()}
    with app._db_lock:
        app._db.execute("INSERT OR REPLACE INTO municipios (municipio, data, ts, provincia) VALUES (?,?,?,?)",
                        (app.clave_municipio(muni, PROV), json.dumps(datos), time.time(), PROV))
        app._db.commit()


def guardado(muni=MUNI):
    with app._db_lock:
        fila = app._db.execute("SELECT data FROM municipios WHERE municipio=?", (app.clave_municipio(muni, PROV),)).fetchone()
    return json.loads(fila[0])


def stats(html_):
    bar = html_.split('class="stats-bar">', 1)[1][:2000]
    return {lab.strip(): v for v, lab in re.findall(r'<div class="stat"><span>([^<]+)</span>([^<]+)</div>', bar)}


def ficha():
    d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
    h = app.render_html([d], muni_filter=MUNI, provincia=PROV)
    return h if isinstance(h, str) else h[0]


def bloque_de(h, titulo):
    return h.split(titulo, 1)[1].split("</details>", 1)[0]


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def setUp(self):
        guardar_inventado()

    def test_ficha_cifras(self):
        s = stats(ficha())
        self.assertEqual(s.get("Contratos"), str(N_SUMAN))
        # UNO, DOS, la concesionaria y la eléctrica del R8; «Varias empresas» no es una empresa
        self.assertEqual(s.get("Empresas únicas"), "4")
        self.assertEqual(s.get("Importe total"), app.fmt_eur(str(float(SUMAN))))

    def test_ficha_bloques_y_notas(self):
        h = ficha()
        for titulo, dentro in BLOQUES.items():
            self.assertIn(titulo, h)
            b = bloque_de(h, titulo)
            for t in dentro:
                self.assertIn(t, b)
        self.assertIn("se cuenta una sola vez", h)
        self.assertIn("2 lotes más de adhesiones a contratos de centrales de compras repiten el mismo importe", h)
        self.assertIn(R.VARIAS_EMPRESAS, h)
        self.assertIn("Adjudicado a 3 empresas", h)
        self.assertIn("prorroga-badge", h)
        tabla = h.split('class="stats-bar">', 1)[1].split("Ingresos del ayuntamiento", 1)[0]
        for t in ("Enajenación de la parcela", "Acuerdo marco inventado de suministro", "aparcamiento",
                  "Adhesión al contrato derivado"):
            self.assertNotIn(t, tabla, "fuera de la tabla de contratos")
        # la fila de R4 no enseña la empresa guardada
        fila_r4 = h.split("Obra inventada en tres lotes", 1)[0].rsplit("<tr>", 1)[1]
        self.assertNotIn("EMPRESA INVENTADA TRES", fila_r4)

    def test_reparto_entre_empresas(self):
        d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
        h = app._concentracion_html(d["contratos"] * 3, [])
        self.assertNotIn(R.VARIAS_EMPRESAS, h)
        self.assertNotIn("PROMOTORA", h)

    def test_rankings_y_portada(self):
        datos = app._db_municipios_ligeros(PROV)
        d = next(x for x in datos if x["municipio"] == MUNI)
        self.assertEqual(d["total_contratos"], N_SUMAN)
        self.assertAlmostEqual(sum(c["importe_num"] for c in d["contratos"]), SUMAN)
        top_n, top_imp = app._calcular_rankings(datos)
        nombres = [g["empresa"] for g in top_n + top_imp]
        for x in (R.VARIAS_EMPRESAS, "EMPRESA INVENTADA TRES SL", "PROMOTORA INVENTADA SL"):
            self.assertNotIn(x, nombres)
        dos = [g for g in top_imp if g["empresa"] == "EMPRESA INVENTADA DOS SA"]
        self.assertTrue(dos and abs(dos[0]["importe"] - 60_000) < 0.01, dos)

    def test_buscador(self):
        n, imp = app._totales_ficha(app.clave_municipio(MUNI, PROV))
        self.assertEqual(n, N_SUMAN)
        self.assertAlmostEqual(imp, SUMAN)

    def test_lo_guardado_no_cambia_y_se_guarda_entero(self):
        d = app._db_get_municipio(MUNI, PROV)
        self.assertEqual(len(d["contratos"]), len(CONTRATOS), "la lectura normal no aplica las reglas")
        d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
        self.assertEqual(len(d["contratos"]), N_SUMAN)
        app._db_set_municipio(MUNI, d, PROV)
        g = guardado()
        self.assertEqual(len(g["contratos"]), len(CONTRATOS))
        self.assertEqual(g["total_contratos"], len(CONTRATOS))
        for k in ("licitaciones_fallidas",) + R.BLOQUES_APARTE:
            self.assertNotIn(k, g)
        for c in g["contratos"]:
            for k in R.CLAVES_DE_LECTURA:
                self.assertNotIn(k, c)
        self.assertIn("EMPRESA INVENTADA TRES SL", [c["empresa"] for c in g["contratos"]])
        self.assertNotIn(R.VARIAS_EMPRESAS, [c["empresa"] for c in g["contratos"]])

    def test_indice_de_empresas(self):
        with mock.patch.object(app, "EMPRESAS_DB_PREFIJO", os.path.join(os.environ["DATA_DIR"], "empresas_prueba_")):
            ruta = app._empresas_construir()
        import sqlite3
        con = sqlite3.connect(ruta)
        try:
            filas = {clave: con.execute("SELECT nota, suma, titulo FROM c WHERE clave=? ORDER BY titulo", (clave,)).fetchall()
                     for clave in (NIF_UNO, NIF_DOS, NIF_TRES, NIF_PROM, NIF_CONC, NIF_ELEC, NIF_LOTE)}
            imp = dict(con.execute("SELECT clave, imp_sin FROM empresas").fetchall())
        finally:
            con.close()
        self.assertEqual(len(filas[NIF_UNO]), 3, "el repetido con otro enlace (R5) no entra")
        self.assertIn("prorroga", [f[0] for f in filas[NIF_UNO]])
        self.assertAlmostEqual(imp[NIF_UNO], 260_000)
        self.assertEqual([(f[0], f[1]) for f in filas[NIF_TRES]], [("varias-empresas", 0.0)])
        self.assertAlmostEqual(imp.get(NIF_TRES, 0.0), 0.0)
        self.assertEqual({f[0] for f in filas[NIF_PROM]}, {"venta-cesion"})
        self.assertAlmostEqual(imp.get(NIF_PROM, 0.0), 0.0)
        self.assertAlmostEqual(imp[NIF_DOS], 60_000)
        self.assertIn("techo-am", [f[0] for f in filas[NIF_DOS]])
        self.assertAlmostEqual(imp[NIF_CONC], 1_000_000)
        self.assertIn("concesion", [f[0] for f in filas[NIF_CONC]])
        self.assertEqual([(f[0], f[1]) for f in filas[NIF_ELEC]], [("adhesion-central", 0.0)])
        self.assertAlmostEqual(imp.get(NIF_ELEC, 0.0), 0.0)
        self.assertEqual([(f[0], f[1]) for f in filas[NIF_LOTE]], [("presupuesto", 500_000.0)], "R8: un solo lote, y suma")
        self.assertAlmostEqual(imp[NIF_LOTE], 500_000)

    def test_indice_de_transparencia_opcion_b(self):
        clave = app.clave_municipio(MUNI, PROV)
        pob = {clave: {"municipio": MUNI, "provincia": PROV, "poblacion": 1000}}
        with mock.patch.object(app, "POBLACION", pob):
            filas = app._calcular_indice_transparencia()
        f = next(x for x in filas if x["municipio"] == MUNI)
        self.assertEqual(f["n_contratos"], len(CONTRATOS) - 1, "solo se quita el repetido con otro enlace (R5)")

    def test_entidad(self):
        app._entidades_tablas()
        app._guardar_contratos_entidad("ent-reglas", "mancomunidad", "Mancomunidad Inventada", PROV,
                                       [json.loads(json.dumps(c)) for c in CONTRATOS])
        with app._db_lock:
            n, imp = app._db.execute("SELECT n, importe FROM entidades_locales WHERE clave='ent-reglas'").fetchone()
        self.assertEqual(n, N_SUMAN)
        self.assertAlmostEqual(imp, SUMAN)
        h, code = app.render_entidad_html({"id": ["ent-reglas"]})
        self.assertEqual(code, 200)
        self.assertIn("Ingresos de la entidad por ventas y cesiones", h)
        self.assertIn("Acuerdos marco y sistemas dinámicos: techo de gasto", h)
        self.assertIn("Adhesiones a contratos de centrales de compras", h)
        self.assertIn("no lo que le toca a la entidad", h)


ENTRY = """<entry><id>https://ejemplo.invalid/entry/INVLOTES</id>
<link href="https://ejemplo.invalid/detalle?idEvl=INVLOTES"/>
<summary type="text">Id licitación: EXP-LOTES; Órgano de Contratación: Ayuntamiento de Villaregla; Importe: 500000.00 EUR; Estado: ADJ</summary>
<title>Obra inventada en dos lotes</title><updated>2026-01-01T00:00:00Z</updated>
<cac-place-ext:ContractFolderStatus><cbc-place-ext:ContractFolderStatusCode>ADJ</cbc-place-ext:ContractFolderStatusCode>
<cac:ProcurementProject><cbc:Name>Obra inventada</cbc:Name><cbc:TypeCode>3</cbc:TypeCode>
<cac:BudgetAmount><cbc:EstimatedOverallContractAmount>600000</cbc:EstimatedOverallContractAmount>
<cbc:TotalAmount>605000</cbc:TotalAmount><cbc:TaxExclusiveAmount>500000</cbc:TaxExclusiveAmount></cac:BudgetAmount>
</cac:ProcurementProject>
<cac:ProcurementProjectLot><cbc:ID schemeName="ID_LOTE">1</cbc:ID><cac:ProcurementProject><cbc:Name>Lote 1</cbc:Name>
<cac:BudgetAmount><cbc:TaxExclusiveAmount>300000</cbc:TaxExclusiveAmount></cac:BudgetAmount></cac:ProcurementProject></cac:ProcurementProjectLot>
<cac:ProcurementProjectLot><cbc:ID schemeName="ID_LOTE">2</cbc:ID><cac:ProcurementProject><cbc:Name>Lote 2</cbc:Name>
<cac:BudgetAmount><cbc:TaxExclusiveAmount>200000</cbc:TaxExclusiveAmount></cac:BudgetAmount></cac:ProcurementProject></cac:ProcurementProjectLot>
<cac:TenderingProcess><cbc:ProcedureCode>1</cbc:ProcedureCode><cbc:ContractingSystemCode>0</cbc:ContractingSystemCode></cac:TenderingProcess>
<cac:TenderResult><cbc:ResultCode>8</cbc:ResultCode><cbc:AwardDate>2025-06-01</cbc:AwardDate>
<cac:WinningParty><cac:PartyIdentification><cbc:ID schemeName="NIF">B00000011</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>EMPRESA INVENTADA UNO SL</cbc:Name></cac:PartyName></cac:WinningParty>
<cac:AwardedTenderedProject><cbc:ProcurementProjectLotID>1</cbc:ProcurementProjectLotID></cac:AwardedTenderedProject></cac:TenderResult>
<cac:TenderResult><cbc:ResultCode>8</cbc:ResultCode><cbc:AwardDate>2025-06-01</cbc:AwardDate>
<cac:WinningParty><cac:PartyIdentification><cbc:ID schemeName="NIF">B00000022</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>EMPRESA INVENTADA DOS SA</cbc:Name></cac:PartyName></cac:WinningParty>
<cac:AwardedTenderedProject><cbc:ProcurementProjectLotID>2</cbc:ProcurementProjectLotID></cac:AwardedTenderedProject></cac:TenderResult>
</cac-place-ext:ContractFolderStatus></entry>"""


class LecturaDelXml(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def test_codigos_y_reparto_por_lotes(self):
        filas = app._entry_to_contratos(ENTRY)
        self.assertEqual(len(filas), 2, filas)
        uno, dos = filas
        self.assertEqual((uno["empresa"], uno["importe_num"], uno["importe_tipo"]),
                         ("EMPRESA INVENTADA UNO SL", 300_000.0, "presupuesto_lotes"))
        self.assertEqual((dos["empresa"], dos["importe_num"]), ("EMPRESA INVENTADA DOS SA", 200_000.0))
        self.assertTrue(dos["url"].endswith("#adj-B00000022"))
        for f in filas:
            self.assertEqual((f["tipo_place"], f["sistema_place"], f["valor_estimado_num"],
                              f["presupuesto_licitacion_num"], f["n_adjudicatarios"]), ("3", "0", 600000.0, 500000.0, 2))
            self.assertEqual(R.varias_sin_reparto(f), 0)

    def test_sin_presupuesto_de_lotes_varias_empresas(self):
        sin = re.sub(r"<cac:ProcurementProjectLot>.*?</cac:ProcurementProjectLot>", "", ENTRY, flags=re.S)
        filas = app._entry_to_contratos(sin)
        self.assertEqual(len(filas), 1)
        self.assertEqual((filas[0]["importe_tipo"], filas[0]["n_adjudicatarios"]), ("presupuesto", 2))
        self.assertEqual(R.varias_sin_reparto(filas[0]), 2)


class RellenoDeCodigos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def test_una_vez(self):
        muni = "Villarrelleno de Prueba"
        sin_codigos = [contrato(21, "EMPRESA INVENTADA SIETE SA", "B00000077", 7_000_000, "Suministro inventado de energía"),
                       contrato(22, "EMPRESA INVENTADA SEIS SL", "B00000066", 50_000, "Servicio inventado")]
        guardar_inventado(sin_codigos, muni)
        ruta = os.path.join(os.environ["DATA_DIR"], "tipos_prueba.json.gz")
        with gzip.open(ruta, "wt", encoding="utf-8") as f:
            json.dump({"version": 1, "lic": {"INV21": ["1", "1", 7_000_000, 7_000_000, 4]}}, f)
        with mock.patch.object(app, "TIPOS_CONTRATO_PLACE_FILE", ruta), mock.patch.object(app, "_DISCO_CONFIABLE", True):
            app._aplicar_tipos_place()
            g = guardado(muni)
            self.assertEqual({k: g["contratos"][0].get(k) for k in ("tipo_place", "sistema_place", "n_adjudicatarios")},
                             {"tipo_place": "1", "sistema_place": "1", "n_adjudicatarios": 4})
            self.assertNotIn("tipo_place", g["contratos"][1])
            self.assertEqual(g["contratos"][0]["importe_num"], 7_000_000, "no cambia ningún otro campo")
            n, imp = app._totales_ficha(app.clave_municipio(muni, PROV))
            self.assertEqual((n, imp), (1, 50_000.0), "el acuerdo marco (R2) ya no suma")
            # segunda vez: misma huella, no vuelve a recorrer
            with mock.patch.object(app, "_rellenar_codigos_place", side_effect=AssertionError("otra vez")):
                app._aplicar_tipos_place()


if __name__ == "__main__":
    unittest.main(verbosity=2)
