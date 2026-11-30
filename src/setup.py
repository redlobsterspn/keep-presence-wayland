#!/usr/bin/env python

from setuptools import setup

with open('requirements.txt') as f:
    install_requires = f.read().splitlines()

setup(
  name='keep-presence',
  version='2.0.0',
  install_requires=install_requires,
  scripts=[
    'keep-presence.py',
  ]
)
