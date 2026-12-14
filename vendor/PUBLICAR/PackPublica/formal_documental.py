"""Conservación Lean de definiciones textuales, sin fingir pruebas.
Autor: Víctor Estrada Díaz. https://estradad.es/licencia.php.
"""
import json

def generar_documental(md, graph, classified):
    nodes=[item.source for item in classified]
    if not nodes or any(n.formulas or n.kind not in {'definition','constant','concept'} for n in nodes):return None
    lines=['-- PUBLICAR_DOCUMENTAL_V1: traducción documental, no formalización ejecutable ni prueba.',
        '-- STATUS: PRESERVED_NOT_FULLY_INTERPRETED; NO_KERNEL_CERTIFICATION',
        'namespace PublicarDocumental','structure DocumentaryNode where',
        '  ident : String','  kind : String','  source : String','  dependencies : List String','',
        'def sourceDocument : String := '+json.dumps(md.texto,ensure_ascii=False),'']
    names=[]
    for index,node in enumerate(nodes):
        name='documentaryNode'+str(index);names.append(name)
        lines += ['-- FORMAL_NODE: '+node.node_id,
                  '-- DEMUESTRA_ASSERTION: '+node.node_id+'|DOCUMENTAL|NO_APLICA',
                  'def '+name+' : DocumentaryNode := {',
                  '  ident := '+json.dumps(node.node_id,ensure_ascii=False)+',',
                  '  kind := '+json.dumps(node.kind,ensure_ascii=False)+',',
                  '  source := '+json.dumps(node.prose,ensure_ascii=False)+',',
                  '  dependencies := ['+', '.join(json.dumps(d,ensure_ascii=False) for d in node.deps)+']','}','']
    lines+=['def documentaryNodes : List DocumentaryNode := ['+', '.join(names)+']','end PublicarDocumental','']
    from .autoria import resolve_authors,author_comment
    from .licencia_autor import comentario
    return author_comment(resolve_authors(md.texto),'--')+'\n'.join(lines)+comentario('--')

def generar_prolog_documental(md, graph, nodes):
    if not nodes or any(n.formulas or n.kind not in {'definition','constant','concept'} for n in nodes):return None
    atom=lambda value:"'"+str(value).replace('\\','\\\\').replace("'","''")+"'"
    lines=['% PUBLICAR_DOCUMENTAL_V1: conservación documental sin prueba deductiva.',
           'verification_status(documental_no_demostracion).',
           'document_source('+json.dumps(md.texto,ensure_ascii=False)+').']
    for node in nodes:
        lines += ['% FORMAL_NODE: '+node.node_id,
                  'documentary_node('+atom(node.node_id)+', '+atom(node.kind)+', '+json.dumps(node.prose,ensure_ascii=False)+', ['+', '.join(atom(d) for d in node.deps)+']).']
    lines+=['go :- format("CONTENIDO DOCUMENTAL CONSERVADO. NO ES UNA DEMOSTRACION NI UNA CERTIFICACION.~n", []).',
            ':- initialization((go, halt(0)), main).','']
    from .autoria import resolve_authors,author_comment
    from .licencia_autor import comentario
    return author_comment(resolve_authors(md.texto),'%')+'\n'.join(lines)+comentario('%')
