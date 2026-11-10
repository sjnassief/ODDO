# -*- coding: utf-8 -*-
from . import models
from .hooks import grant_creator_group


def post_init_hook(env):
    grant_creator_group(env)
