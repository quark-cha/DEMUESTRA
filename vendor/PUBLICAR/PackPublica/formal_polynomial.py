"""Álgebra racional exacta para reconocer identidades, no para asumirlas.
Autor: Víctor Estrada Díaz — https://estradad.es/licencia.php
"""
from fractions import Fraction
from collections import Counter


class NotPolynomial(ValueError):
    pass


def add(a,b):
    out=dict(a)
    for m,c in b.items():out[m]=out.get(m,Fraction(0))+c
    return {m:c for m,c in out.items() if c}


def scale(a,c):return {m:v*c for m,v in a.items() if v*c}


def mul(a,b):
    out={}
    for ma,ca in a.items():
        for mb,cb in b.items():
            powers=Counter(dict(ma));powers.update(dict(mb))
            m=frozenset(powers.items())
            out[m]=out.get(m,Fraction(0))+ca*cb
    if len(out)>512:raise NotPolynomial('Polinomio demasiado grande')
    return {m:c for m,c in out.items() if c}


def polynomial(node):
    if node.kind=='number':
        c=Fraction(node.value);return {frozenset():c} if c else {}
    if node.kind=='unary' and node.value=='NEG':return scale(polynomial(node.children[0]),-1)
    if node.kind=='binary':
        a,b=node.children
        if node.value=='PLUS':return add(polynomial(a),polynomial(b))
        if node.value=='MINUS':return add(polynomial(a),scale(polynomial(b),-1))
        if node.value=='MUL':return mul(polynomial(a),polynomial(b))
        if node.value=='DIV':
            denominator=polynomial(b)
            if set(denominator)!={frozenset()} or not denominator[frozenset()]:raise NotPolynomial('Division no constante')
            return scale(polynomial(a),1/denominator[frozenset()])
    if node.kind=='power':
        base,power=node.children
        if power.kind!='number' or not str(power.value).isdigit() or int(power.value)>16:raise NotPolynomial('Exponente no natural acotado')
        out={frozenset():Fraction(1)}
        for _ in range(int(power.value)):out=mul(out,polynomial(base))
        return out
    if node.kind in {'identifier','subscript','call','apply','derivative','decorated'}:
        return {frozenset({(node,1)}):Fraction(1)}
    raise NotPolynomial('Expresion no polinomica')


def difference(a,b):return add(polynomial(a),scale(polynomial(b),-1))


def proportional(a,b):
    if not b:return Fraction(0) if not a else None
    k=next(iter(a.values()))/b.get(next(iter(a)),0) if a and b.get(next(iter(a)),0) else None
    return k if k is not None and scale(b,k)==a else None


def univariate(node,variable):
    out={}
    for monomial,c in polynomial(node).items():
        if any(atom!=variable for atom,_ in monomial):raise NotPolynomial('Coeficiente no racional')
        degree=sum(n for _,n in monomial)
        out[degree]=out.get(degree,Fraction(0))+c
    return {n:c for n,c in out.items() if c}


def rational(node,variable):
    one={frozenset():Fraction(1)}
    if node.kind=='binary' and node.value=='DIV':
        an,ad=rational(node.children[0],variable);bn,bd=rational(node.children[1],variable)
        return mul(an,bd),mul(ad,bn)
    if node.kind=='binary' and node.value in {'PLUS','MINUS','MUL'}:
        an,ad=rational(node.children[0],variable);bn,bd=rational(node.children[1],variable)
        if node.value=='MUL':return mul(an,bn),mul(ad,bd)
        return add(mul(an,bd),scale(mul(bn,ad),-1 if node.value=='MINUS' else 1)),mul(ad,bd)
    if node.kind=='unary' and node.value=='NEG':
        a,b=rational(node.children[0],variable);return scale(a,-1),b
    univariate(node,variable)
    return polynomial(node),one


def lean_fraction(value):
    value=Fraction(value)
    return f'({value.numerator} : ℝ)' if value.denominator==1 else f'(({value.numerator} : ℝ) / {value.denominator})'

# Código HL3; condiciones éticas y atribución: https://estradad.es/licencia.php.
