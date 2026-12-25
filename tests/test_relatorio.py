"""Relatório: margem de erro, valor-q, formatação pt-BR e arquivos gerados (determinísticos e escapados)."""
import json
import re

import pytest

from conftest import TITULO_COM_HTML
from radar import analises, relatorio


def test_margem_95():
    # p1 = 50% de 4 vagas, p2 = 100% de 8: 1,96 * raiz(0,25/4) = 0,49
    assert relatorio.margem_95(0.5, 4, 1.0, 8) == 49.0
    assert relatorio.margem_95(0.75, 4, 1.0, 8) == 42.4
    assert relatorio.margem_95(0.5, 0, 0.5, 10) is None


def test_formatacao_pt_br():
    assert relatorio.inteiro(1506) == "1.506"
    assert relatorio.decimal(1234.5) == "1.234,5"
    assert relatorio.pct(78.4) == "78,4%" and relatorio.pct(32) == "32,0%" and relatorio.pct(None) == "—"
    assert relatorio.sinal(20.3) == "+20,3" and relatorio.sinal(-18.5) == "−18,5" and relatorio.sinal(0) == "0,0"
    assert relatorio.data_br("2026-11-12T19:16:06+00:00") == "12/11/2026"
    assert relatorio.data_hora_utc("2026-11-12T19:16:06+00:00") == "12/11/2026, 19:16 UTC"
    assert relatorio.plural(1, "diz", "dizem") == "diz" and relatorio.plural(0, "diz", "dizem") == "dizem"


def test_fisher_bate_com_valores_calculados_a_mao():
    # 2 de 4 contra 8 de 8: C(4,2)*C(8,8) / C(12,10) = 6/66, e nenhuma outra tabela é tão rara
    assert relatorio.fisher(2, 4, 8, 8) == pytest.approx(6 / 66)
    # chá da Fisher: 3 de 4 contra 1 de 4
    assert relatorio.fisher(3, 4, 1, 4) == pytest.approx(34 / 70)
    assert relatorio.fisher(0, 0, 1, 4) is None


def test_fisher_nao_se_engana_com_grupo_zerado():
    # 0 de 25 contra 12 de 55 (BigQuery em 21/12/2026): a margem de Wald dava 10,9 p.p. para
    # uma diferença de 21,8; o valor-p exato é 0,014 e não resiste a 24 comparações.
    assert relatorio.margem_95(0, 25, 12 / 55, 55) == 10.9
    p = relatorio.fisher(0, 25, 12, 55)
    assert p == pytest.approx(0.0144, abs=1e-4)
    assert relatorio.benjamini_hochberg([p] + [0.5] * 23)[0] > relatorio.NIVEL_Q


def test_benjamini_hochberg():
    # exemplo com m=4: q = p*m/posição, nunca decrescente na ordem dos p
    assert relatorio.benjamini_hochberg([0.01, 0.04, 0.03, 0.5]) == pytest.approx([0.04, 0.16 / 3, 0.16 / 3, 0.5])
    assert relatorio.benjamini_hochberg([]) == []


def test_diferenca_clara_depende_do_valor_q(banco_conhecido):
    conn = analises.abrir_somente_leitura(banco_conhecido)
    d = relatorio.calcular(conn)
    conn.close()
    por_skill = {l["skill"]: l for l in d["skills_por_nivel_dados"]}
    # Python: |−50| passa da margem de 49, mas p = 0,091 com 12 vagas não é evidência
    assert (por_skill["Python"]["margem_95_pp"], por_skill["Python"]["valor_q"]) == (49.0, 0.182)
    assert (por_skill["SQL"]["margem_95_pp"], por_skill["SQL"]["valor_q"]) == (42.4, 0.333)
    assert not any(l["diferenca_clara"] for l in por_skill.values())


def test_frase_de_achado_so_com_diferenca_clara(banco_conhecido):
    conn = analises.abrir_somente_leitura(banco_conhecido)
    d = relatorio.calcular(conn)
    conn.close()
    frases = " ".join(relatorio._frases(d))
    assert "Nenhuma das 2 skills comparadas" in frases and "Python (−50,0 p.p.)" not in frases
    d["skills_por_nivel_dados"][0]["diferenca_clara"] = True
    skill = d["skills_por_nivel_dados"][0]["skill"]
    assert f"resistem à correção para 2 comparações: {skill}" in " ".join(relatorio._frases(d))


def test_avisa_quando_uma_empresa_domina_o_grupo_de_entrada(banco_conhecido):
    conn = analises.abrir_somente_leitura(banco_conhecido)
    d = relatorio.calcular(conn)
    conn.close()
    assert d["concentracao_entrada"] == [{"empresa": "Alfa", "vagas": 4, "total": 4, "pct": 100.0}]
    assert "<strong>Alfa</strong> publica 4 das 4 vagas" in " ".join(relatorio._frases(d))
    d["concentracao_entrada"][0]["pct"] = 12.0
    assert "Alfa" not in " ".join(relatorio._frases(d))



@pytest.fixture
def gerado(banco_conhecido, tmp_path):
    pasta = tmp_path / "docs"
    relatorio.gerar(banco_conhecido, pasta)
    return pasta


def test_gera_pagina_com_a_data_da_coleta(gerado):
    pagina = (gerado / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"\{\{\w+\}\}", pagina)  # nenhum marcador sobrou
    assert "10/11/2026" in pagina           # data da última coleta
    assert ">12<" in pagina                 # vagas de dados no bloco do topo
    assert "Nenhuma das 2 skills comparadas" in pagina  # nada resiste à correção
    assert "Python (−50,0 p.p.)" not in pagina          # maior que a margem não basta
    assert "das 12 vagas de dados dizem estágio ou júnior" in pagina  # 3 dizem
    assert "1 não diz o nível" in pagina


def test_json_embutido_e_igual_ao_arquivo_de_agregados(gerado):
    pagina = (gerado / "index.html").read_text(encoding="utf-8")
    bruto = re.search(r'<script id="dados" type="application/json">(.*?)</script>', pagina, re.S).group(1)
    embutido = json.loads(bruto)
    arquivo = json.loads((gerado / "dados" / "agregados.json").read_text(encoding="utf-8"))
    assert embutido == arquivo
    assert arquivo["panorama"][0]["vagas_dados"] == 12


def test_lista_de_vagas_bate_com_o_panorama(gerado):
    d = json.loads((gerado / "dados" / "agregados.json").read_text(encoding="utf-8"))
    vagas = d["vagas_dados"]
    assert len(vagas) == d["panorama"][0]["vagas_dados"]
    skills = {v["titulo"]: v["skills"] for v in vagas}
    assert skills["Vaga A1"] == "Power BI|Python|SQL" and skills["Vaga A4"] is None
    assert "Vaga D0" not in skills  # encerrada


def test_texto_das_vagas_e_escapado(gerado):
    pagina = (gerado / "index.html").read_text(encoding="utf-8")
    assert TITULO_COM_HTML not in pagina                        # nem cru no HTML, nem cru no JSON
    assert "Dev Júnior &lt;/script&gt;&lt;b&gt;x" in pagina      # na tabela
    assert "Dev Júnior <\\/script><b>x" in pagina                # no JSON (</ vira <\/)


def test_gerar_duas_vezes_produz_os_mesmos_bytes(banco_conhecido, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    relatorio.gerar(banco_conhecido, a)
    relatorio.gerar(banco_conhecido, b)
    for nome in ("index.html", "dados/agregados.json"):
        assert (a / nome).read_bytes() == (b / nome).read_bytes()
        assert b"\r\n" not in (a / nome).read_bytes()


def test_marcador_sem_valor_e_erro(banco_conhecido, tmp_path, monkeypatch):
    modelo = tmp_path / "modelo.html"
    modelo.write_text("<p>{{nao_existe}}</p>", encoding="utf-8")
    monkeypatch.setattr(relatorio, "MODELO", modelo)
    with pytest.raises(KeyError, match="nao_existe"):
        relatorio.gerar(banco_conhecido, tmp_path / "saida")
