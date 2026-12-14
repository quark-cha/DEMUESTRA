from .seleccion_md import exigir_fuente_demostracion
import json as json_lib
import re

from .base import Publicacion
from .autoria import resolve_authors
from .adec_contract import validate_artifact


class Json(Publicacion):
    carpeta_salida = "json"
    extension = ".json"

    VALID_KINDS = {
        "foundation",
        "definition",
        "constant",
        "axiom",
        "postulate",
        "proposition",
        "lemma",
        "theorem",
        "corollary",
        "concept",
        "experiment",
        "self_validation",
        "meta_validation",
    }

    PREFIX_KIND = {
        "D": "definition",
        "A": "foundation",
        "P": "proposition",
        "T": "theorem",
    }

    PROOF_BEARING_KINDS = {
        "lemma",
        "proposition",
        "theorem",
        "corollary",
        "self_validation",
        "meta_validation",
    }

    HEADING_RE = re.compile(r"^(?P<marks>#{1,6})\s+(?P<title>.+?)\s*$", re.MULTILINE)
    DEP_RE = re.compile(r"^\s*(?:deps?|dependencias?)\s*:\s*(?P<deps>.+?)\s*$", re.IGNORECASE)
    AUTHOR_RE = re.compile(r"\*\*(?:autor|author)\s*:\*\*\s*(?P<author>.+?)(?:\s{2,}|\n|$)", re.IGNORECASE)
    FRAMEWORK_RE = re.compile(r"\*\*(?:marco|framework)\s*:\*\*\s*(?P<framework>.+?)(?:\s{2,}|\n|$)", re.IGNORECASE)
    MARKER_PATTERN = (
        r"[DAPT]_(?:\{(?:[^{}]|\{[^{}]*\})+\}|\\[A-Za-z]+|[A-Za-z0-9][A-Za-z0-9']*)"
        r"(?:\([^)]*\))?"
    )
    DOLLAR_DECL_RE = re.compile(r"(?m)^[ \t]*\$(?P<marker>" + MARKER_PATTERN + r")\$\s*(?:[—\-:])")
    BARE_DECL_RE = re.compile(r"(?m)^[ \t]*(?P<marker>" + MARKER_PATTERN + r")\s*:")
    MARKER_RE = re.compile(r"\$?(?P<marker>" + MARKER_PATTERN + r")\$?")

    def __init__(self, md_obj):
        exigir_fuente_demostracion(md_obj.fichero)
        super().__init__(md_obj.documento)
        self.origen = md_obj
        self.md = md_obj
        self.forzado = getattr(md_obj, 'forzado', False)
        cached = self._cached_content()
        self.contenido = cached if cached is not None else self._generar()

    def _title(self, text):
        match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        if match:
            return match.group(1).strip()
        return self.md.fichero.stem

    def _clean_inline(self, value):
        value = str(value or "")
        value = re.sub(r"\s+", " ", value)
        return value.strip(" -—:\t\r\n")

    def _slug(self, value):
        value = str(value or "").strip()
        value = re.sub(r"\\([A-Za-z]+)", r"\1", value)
        value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
        return value or "node"

    def _marker_id(self, marker):
        marker = str(marker or "").strip().strip("$")
        prefix, raw = marker.split("_", 1)
        raw = raw.strip()
        if raw.startswith("{") and raw.endswith("}"):
            raw = raw[1:-1].strip()
        raw = raw.replace("{", "").replace("}", "")
        raw = re.sub(r"\\(?:rm|mathrm)\s*", "", raw).strip()
        raw = raw.replace("'", "_prime")
        raw = re.sub(r"\\([A-Za-z]+)", r"\1", raw)
        raw = re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_")
        return f"{prefix}_{raw or 'X'}"

    def _heading_at(self, headings, pos):
        current = None
        for heading in headings:
            if heading.start() > pos:
                break
            current = heading.group("title").strip()
        return current

    def _find_declarations(self, text):
        headings = list(self.HEADING_RE.finditer(text))
        declarations = []
        seen_at = set()

        for regex in (self.DOLLAR_DECL_RE, self.BARE_DECL_RE):
            for match in regex.finditer(text):
                node_id = self._marker_id(match.group("marker"))
                if node_id in {"D_X", "A_X", "P_X", "T_X"}:
                    continue
                key = (node_id, match.start())
                if key in seen_at:
                    continue
                seen_at.add(key)
                declarations.append(
                    {
                        "id": node_id,
                        "prefix": node_id.split("_", 1)[0],
                        "start": match.start(),
                        "end": match.end(),
                        "heading": self._heading_at(headings, match.start()),
                    }
                )

        declarations.sort(key=lambda item: item["start"])
        occurrences = {}
        for item in declarations:
            base_id = item["id"]
            occurrence = occurrences.get(base_id, 0) + 1
            occurrences[base_id] = occurrence
            item["base_id"] = base_id
            if occurrence > 1:
                item["id"] = f"{base_id}_{occurrence}"
        return declarations

    def _explicit_deps(self, body):
        deps = []
        cleaned_lines = []
        for line in body.splitlines():
            match = self.DEP_RE.match(line)
            if not match:
                cleaned_lines.append(line)
                continue
            deps.extend(dep.strip() for dep in re.split(r"[,;]", match.group("deps")) if dep.strip())
        return deps, "\n".join(cleaned_lines).strip()

    def _referenced_ids(self, body, valid_previous_ids):
        refs = []
        for match in self.MARKER_RE.finditer(body):
            ref = self._marker_id(match.group("marker"))
            if ref in valid_previous_ids and ref not in refs:
                refs.append(ref)
        return refs

    def _fallback_deps(self, nodes, kind):
        if kind not in self.PROOF_BEARING_KINDS:
            return []

        preferred = [
            node["id"]
            for node in nodes
            if node.get("kind") in {"foundation", "definition", "axiom", "postulate", "proposition", "lemma", "theorem"}
        ]
        return preferred[-3:]

    def _measurement_relationship(self, deps):
        if len(deps) < 2:
            return None
        # ADEC v0.8.6 admite: additive, substitutive, overlapping, unclear.
        # Los deps generados son premisas conjuntas, no alternativas.
        return "additive"

    def _description_name(self, node_id, heading, body):
        body = body.strip()
        first_line = next((line.strip() for line in body.splitlines() if line.strip()), "")
        first_line = re.sub(
            r"^\$?[DAPT]_(?:\{\\rm\s+[^}]+\}|\{[^}]+\}|[A-Za-z][A-Za-z0-9']*)\$?\s*(?:[—\-:])\s*",
            "",
            first_line,
        )
        name = self._clean_inline(first_line) or self._clean_inline(heading) or node_id
        if len(name) > 140:
            name = name[:137].rstrip() + "..."
        description = body or name
        return name, description

    def _proof_steps(self, body):
        parts = []
        # Blank lines inside a display formula or code fence are not proof boundaries.
        blocks = re.split(r"(\$\$[\s\S]*?\$\$|```[\s\S]*?```)", body)
        for block in blocks:
            chunks = [block] if block.startswith(("$$", "```")) else re.split(r"\n[ \t]*\n", block)
            for chunk in chunks:
                chunk = chunk.strip()
                if chunk and chunk not in {"---", "$$", "\\boxed{"}:
                    parts.append(chunk)
        return parts

    def _proof_from_body(self, body):
        steps = self._proof_steps(body)
        if not steps:
            return None

        proof = {
            "method": "derivation",
            "status": "declared",
            "steps": steps,
            "source_text": body,
            "extraction": "complete_source_blocks",
        }

        return proof

    def _append_heading_theorems(self, text, nodes):
        if any(node.get("kind") == "theorem" for node in nodes):
            return nodes

        headings = list(self.HEADING_RE.finditer(text))
        candidates = [
            (index, heading)
            for index, heading in enumerate(headings)
            if heading.start() > 500 and "teorema" in heading.group("title").lower()
        ]
        if not candidates:
            return nodes

        used_ids = {node["id"] for node in nodes}
        for index, heading in candidates[-1:]:
            title = heading.group("title").strip()
            body_start = heading.end()
            body_end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            body = text[body_start:body_end].strip()
            node_id = "T_" + self._slug(title)
            base_id = node_id
            suffix = 2
            while node_id in used_ids:
                node_id = f"{base_id}_{suffix}"
                suffix += 1
            used_ids.add(node_id)

            deps = self._fallback_deps(nodes, "theorem")
            proof = self._proof_from_body(body or title)
            node = {
                "id": node_id,
                "kind": "theorem",
                "name": title,
                "description": body or title,
                "deps": deps,
                "claim_scope": "existence",
            }
            relationship = self._measurement_relationship(deps)
            if relationship:
                node["measurement_relationship"] = relationship
            if proof:
                node["proof"] = proof
            nodes.append(node)

        return nodes

    def _authors(self, text):
        return resolve_authors(text)

    def _nodes_from_logical_markers(self, text):
        declarations = self._find_declarations(text)
        if not declarations:
            return []

        headings = list(self.HEADING_RE.finditer(text))
        for index, item in enumerate(declarations):
            item["body_start"] = item["start"]
            if index == 0:
                continue
            previous = declarations[index - 1]
            intervening = [heading for heading in headings
                           if previous["end"] <= heading.start() < item["start"]]
            if intervening:
                item["body_start"] = intervening[-1].start()
            if item["body_start"] == item["start"]:
                display_open = text.rfind("$$", 0, item["start"])
                if display_open >= 0 and text.count("$$", 0, item["start"]) % 2 == 1:
                    item["body_start"] = display_open

        declared_ids = {item["id"] for item in declarations}
        nodes = []
        trailing_start = None
        for index, item in enumerate(declarations):
            next_start = declarations[index + 1]["body_start"] if index + 1 < len(declarations) else len(text)
            if index == len(declarations) - 1:
                enclosing = [heading for heading in headings if heading.start() < item["start"]]
                level = len(enclosing[-1].group("marks")) if enclosing else 1
                boundaries = [heading for heading in headings
                              if item["end"] < heading.start() < next_start
                              and len(heading.group("marks")) <= level]
                if boundaries:
                    trailing_start = boundaries[0].start()
                    next_start = trailing_start
            raw_body = text[item["body_start"]:next_start].strip()
            explicit_deps, body = self._explicit_deps(raw_body)
            kind = self.PREFIX_KIND.get(item["prefix"], "concept")
            name, description = self._description_name(item["id"], item.get("heading"), body)

            valid_previous_ids = {node["id"] for node in nodes}
            deps = []
            base_id = item["base_id"]
            if item["id"] != base_id and base_id in valid_previous_ids:
                deps.append(base_id)
            for dep in explicit_deps:
                normalized = self._marker_id(dep) if re.match(r"^[DAPT]_", dep) else dep
                if normalized in declared_ids and normalized not in deps:
                    deps.append(normalized)

            for dep in self._referenced_ids(body, valid_previous_ids):
                if dep not in deps:
                    deps.append(dep)

            if not deps:
                deps = self._fallback_deps(nodes, kind)

            node = {
                "id": item["id"],
                "kind": kind if kind in self.VALID_KINDS else "concept",
                "name": name,
                "description": description,
                "deps": deps,
                "source": {
                    "file": self.md.fichero.name,
                    "start_line": text.count("\n", 0, item["start"]) + 1,
                },
            }

            if item["id"] != base_id:
                node["source"]["restatement_of"] = base_id

            relationship = self._measurement_relationship(deps)
            if relationship:
                node["measurement_relationship"] = relationship

            proof = self._proof_from_body(description)
            if proof and node["kind"] in self.PROOF_BEARING_KINDS:
                node["proof"] = proof

            nodes.append(node)

        nodes = self._append_heading_theorems(text, nodes)
        if trailing_start is not None:
            trailing = text[trailing_start:]
            tail_headings = list(self.HEADING_RE.finditer(trailing))
            used_ids = {node["id"] for node in nodes}
            for heading, node in zip(tail_headings, self._nodes_from_headings(trailing)):
                base_id = node["id"]
                suffix = 2
                while node["id"] in used_ids:
                    node["id"] = f"{base_id}_{suffix}"
                    suffix += 1
                used_ids.add(node["id"])
                node["source"] = {
                    "file": self.md.fichero.name,
                    "start_line": text.count("\n", 0, trailing_start + heading.start()) + 1,
                }
                nodes.append(node)
        return nodes

    def _nodes_from_headings(self, text):
        headings = list(self.HEADING_RE.finditer(text))
        if not headings:
            body = text.strip()
            return [
                {
                    "id": self.md.fichero.stem,
                    "kind": "concept",
                    "name": self.md.fichero.stem,
                    "description": body or self.md.fichero.stem,
                    "deps": [],
                }
            ]

        nodes = []
        used_ids = set()
        for index, heading in enumerate(headings):
            raw_title = heading.group("title").strip()
            node_id = re.sub(r"[^A-Za-z0-9]+", "_", raw_title).strip("_").lower() or "node"
            base_id = node_id
            suffix = 2
            while node_id in used_ids:
                node_id = f"{base_id}_{suffix}"
                suffix += 1
            used_ids.add(node_id)

            body_start = heading.end()
            body_end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            explicit_deps, body = self._explicit_deps(text[body_start:body_end].strip())
            nodes.append(
                {
                    "id": node_id,
                    "kind": "concept",
                    "name": raw_title,
                    "description": body or raw_title,
                    "deps": list(dict.fromkeys(explicit_deps)),
                    **({"measurement_relationship": "unclear"} if len(set(explicit_deps)) >= 2 else {}),
                }
            )
        return nodes

    def _generar(self):
        text = self.md.texto
        nodes = self._nodes_from_logical_markers(text) or self._nodes_from_headings(text)
        data = {
            "schema": "ADEC_nodes_input_v1",
            "title": self._title(text),
            "version": "1.0",
            "validation_mode": "article_analysis",
            "artifact_stage": "extracted_from_markdown",
            "source": self.md.fichero.name,
            "authors": self._authors(text),
            "nodes": nodes,
        }
        from .scientific_review import review_metadata
        notice = review_metadata(text, self.md.fichero.name)
        if notice:
            data['scientific_review_notice'] = notice
        node_count = validate_artifact(data)
        # La compatibilidad de formato se emite aqui; los consumidores no
        # reescriben el JSON formal ni incorporan resultados de otros motores.
        data["adec_compatible"] = True
        data["adec_node_count"] = node_count
        data["adec_access"] = {
            "engine": "ADEC v0.8.6",
            "mode": "remote_url_or_file_upload",
            "automatic_url_json": False,
            "reason": (
                "La web copia la URL publica y descarga el JSON para cargarlo "
                "desde el selector de archivos de ADEC."
            ),
        }
        from .licencia_autor import metadatos
        data["license"] = metadatos()
        return json_lib.dumps(data, ensure_ascii=False, indent=2)

# AUTORÍA, LICENCIAS Y CONDICIONES DE USO
#
# AUTOR: VÍCTOR ESTRADA DÍAZ
# WEB: https://estradad.es/
# LICENCIA Y CONDICIONES DEL AUTOR: https://estradad.es/licencia.php
#
# Todo tercero que utilice material original del autor debe reconocer expresamente
# la autoría de Víctor Estrada Díaz, conservar la referencia a su obra y respetar
# las licencias y condiciones éticas publicadas en la página indicada.
# El autor considera no autorizado y contrario a sus condiciones todo uso que
# omita la atribución exigida o incumpla su licencia ética. El acceso al material
# no elimina estas condiciones ni concede autorización para otros usos.
#
# TEXTOS: CC BY-NC-SA 4.0 — atribución, uso no comercial y compartir igual,
# conforme al texto de la licencia aplicable.
# CÓDIGO: HL3 — consultar sus condiciones y restricciones éticas en la página
# de licencia del autor.
#
# Queda estrictamente prohibido destinar el material original del autor a la
# guerra, la dominación, la explotación, la vigilancia masiva, la discriminación
# o cualquier uso contrario a los derechos humanos, a la dignidad humana o a los
# principios éticos de su licencia.
#
# Conservar la autoría, los avisos y las referencias a las licencias. Este aviso
# no sustituye el texto completo enlazado ni cambia las licencias de materiales
# de terceros.
#
# Licencia y condiciones completas del autor:
# https://estradad.es/licencia.php
