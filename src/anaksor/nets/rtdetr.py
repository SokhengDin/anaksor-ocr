# Copyright (c) 2025 PaddlePaddle Authors. All Rights Reserved.
# Copyright 2024 The HuggingFace Inc. team. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Adapted from PaddleX 3.x (object_detection/modeling/rt_detr.py,
# image_classification/modeling/hgnetv2.py) and HuggingFace transformers (models/rt_detr,
# models/hgnet_v2), through Alpha-OCR's ocr/table/layout.py. Changes: plain PyTorch,
# inference only (no denoising queries, auxiliary heads or training branches), multi-scale
# deformable attention with grid_sample, one output tensor.
"""RT-DETR-L page layout detector (PP-DocLayout_plus-L weights), inference only.

    input   [B, 3, 800, 800] RGB in [0, 1]
    HGNetV2-L backbone      stem /4 -> stages 128 /4, 512 /8, 1024 /16, 2048 /32
    hybrid encoder          1x1 proj to 256 on /8 /16 /32; AIFI (1 transformer layer) on /32;
                            FPN top-down + PAN bottom-up of CSP-RepVGG blocks
    query selection         top-300 encoder tokens -> queries and reference boxes
    decoder                 6 layers: self-attention, multi-scale deformable attention
                            (8 heads, 3 levels, 4 points), FFN; box refined after each layer
    output  [B, 300, 20 + 4]  class logits (20 labels) ++ boxes (cx, cy, w, h) in [0, 1]

RT-DETR: Zhao et al., "DETRs Beat YOLOs on Real-time Object Detection", CVPR 2024,
arXiv:2304.08069. HGNetV2: PaddleClas PP-HGNetV2. Deformable attention: Zhu et al.,
"Deformable DETR", ICLR 2021, arXiv:2010.04159. Weights: PP-DocLayout_plus-L (PaddleOCR 3.0,
arXiv:2507.05595), HF-format safetensors; tensor names as in transformers 4.x
(``checkpoint_names`` also takes the transformers 5 / PaddleX names).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import torch
import torch.nn.functional as F
from torch import nn

LABELS = (
    "paragraph_title", "image", "text", "number", "abstract", "content",
    "figure_title", "formula", "table", "reference", "doc_title", "footnote",
    "header", "algorithm", "footer", "seal", "chart", "formula_number",
    "aside_text", "reference_content",
)  # fmt: skip

DEFAULT_CONFIG: dict[str, Any] = {
    "stem_channels": (3, 32, 48),
    "stage_in_channels": (48, 128, 512, 1024),
    "stage_mid_channels": (48, 96, 192, 384),
    "stage_out_channels": (128, 512, 1024, 2048),
    "stage_num_blocks": (1, 1, 3, 1),
    "stage_num_layers": (6, 6, 6, 6),
    "stage_downsample": (False, True, True, True),
    "stage_light_block": (False, False, True, True),
    "stage_kernel_size": (3, 3, 5, 5),
    "backbone_act": "relu",
    "encoder_in_channels": (512, 1024, 2048),
    "encoder_hidden_dim": 256,
    "encode_proj_layers": (2,),
    "encoder_layers": 1,
    "encoder_attention_heads": 8,
    "encoder_ffn_dim": 1024,
    "encoder_act": "gelu",
    "csp_act": "silu",
    "hidden_expansion": 1.0,
    "positional_encoding_temperature": 10000.0,
    "d_model": 256,
    "num_queries": 300,
    "decoder_layers": 6,
    "decoder_attention_heads": 8,
    "decoder_ffn_dim": 1024,
    "decoder_n_points": 4,
    "decoder_act": "relu",
    "batch_norm_eps": 1e-5,
    "layer_norm_eps": 1e-5,
    "labels": LABELS,
    "image_size": 800,
}


def config_from_hf(hf: Mapping[str, Any] | str | Path) -> dict[str, Any]:
    """Our config from an HF ``rt_detr`` config.json (dict or path)."""
    if not isinstance(hf, Mapping):
        hf = json.loads(Path(hf).read_text())
    bb = hf["backbone_config"]
    unsupported = {
        "use_learnable_affine_block": bb.get("use_learnable_affine_block", False),
        "normalize_before": hf.get("normalize_before", False),
        "learn_initial_query": hf.get("learn_initial_query", False),
        "with_box_refine": not hf.get("with_box_refine", True),
        "extra feature levels": hf["num_feature_levels"] != len(hf["decoder_in_channels"]),
    }
    bad = [k for k, v in unsupported.items() if v]
    if bad:
        raise NotImplementedError(f"unsupported RT-DETR config options: {bad}")
    id2label = hf["id2label"]
    return {
        "stem_channels": tuple(bb["stem_channels"]),
        "stage_in_channels": tuple(bb["stage_in_channels"]),
        "stage_mid_channels": tuple(bb["stage_mid_channels"]),
        "stage_out_channels": tuple(bb["stage_out_channels"]),
        "stage_num_blocks": tuple(bb["stage_num_blocks"]),
        "stage_num_layers": tuple(bb["stage_numb_of_layers"]),
        "stage_downsample": tuple(bb["stage_downsample"]),
        "stage_light_block": tuple(bb["stage_light_block"]),
        "stage_kernel_size": tuple(bb["stage_kernel_size"]),
        "backbone_act": bb.get("hidden_act", "relu"),
        "encoder_in_channels": tuple(hf["encoder_in_channels"]),
        "encoder_hidden_dim": hf["encoder_hidden_dim"],
        "encode_proj_layers": tuple(hf["encode_proj_layers"]),
        "encoder_layers": hf["encoder_layers"],
        "encoder_attention_heads": hf["encoder_attention_heads"],
        "encoder_ffn_dim": hf["encoder_ffn_dim"],
        "encoder_act": hf["encoder_activation_function"],
        "csp_act": hf["activation_function"],
        "hidden_expansion": hf["hidden_expansion"],
        "positional_encoding_temperature": float(hf["positional_encoding_temperature"]),
        "d_model": hf["d_model"],
        "num_queries": hf["num_queries"],
        "decoder_layers": hf["decoder_layers"],
        "decoder_attention_heads": hf["decoder_attention_heads"],
        "decoder_ffn_dim": hf["decoder_ffn_dim"],
        "decoder_n_points": hf["decoder_n_points"],
        "decoder_act": hf["decoder_activation_function"],
        "batch_norm_eps": hf["batch_norm_eps"],
        "layer_norm_eps": hf["layer_norm_eps"],
        "labels": tuple(id2label[str(i)] for i in range(len(id2label))),
        "image_size": DEFAULT_CONFIG["image_size"],
    }


def _act(name: str | None) -> nn.Module:
    return {"relu": nn.ReLU, "silu": nn.SiLU, "gelu": nn.GELU, None: nn.Identity}[name]()


class FrozenBatchNorm2d(nn.Module):
    """Batch norm with fixed statistics (eval mode)."""

    def __init__(self, num_features: int, eps: float = 1e-5):
        super().__init__()
        self.eps = eps
        self.register_buffer("weight", torch.ones(num_features))
        self.register_buffer("bias", torch.zeros(num_features))
        self.register_buffer("running_mean", torch.zeros(num_features))
        self.register_buffer("running_var", torch.ones(num_features))

    def forward(self, x):
        return F.batch_norm(x, self.running_mean, self.running_var, self.weight, self.bias, False, 0.0, self.eps)


class HGConv(nn.Module):
    """Conv (no bias) + BN + optional ReLU, padding (k - 1) // 2."""

    def __init__(self, cin, cout, kernel, stride=1, groups=1, act=True):
        super().__init__()
        self.convolution = nn.Conv2d(cin, cout, kernel, stride, (kernel - 1) // 2, groups=groups, bias=False)
        self.normalization = FrozenBatchNorm2d(cout)
        self.act = act

    def forward(self, x):
        x = self.normalization(self.convolution(x))
        return F.relu(x) if self.act else x


class HGConvLight(nn.Module):
    """1x1 conv (no act), then depthwise kxk conv + ReLU."""

    def __init__(self, cin, cout, kernel):
        super().__init__()
        self.conv1 = HGConv(cin, cout, 1, act=False)
        self.conv2 = HGConv(cout, cout, kernel, groups=cout)

    def forward(self, x):
        return self.conv2(self.conv1(x))


class HGEmbeddings(nn.Module):
    """Stem, stride 4: 3x3/2 conv; 2x2 conv branch || 2x2 max-pool; 3x3/2 conv; 1x1 conv."""

    def __init__(self, stem_channels):
        super().__init__()
        cin, mid, out = stem_channels
        self.stem1 = HGConv(cin, mid, 3, stride=2)
        self.stem2a = HGConv(mid, mid // 2, 2)
        self.stem2b = HGConv(mid // 2, mid, 2)
        self.stem3 = HGConv(mid * 2, mid, 3, stride=2)
        self.stem4 = HGConv(mid, out, 1)
        self.pool = nn.MaxPool2d(kernel_size=2, stride=1, ceil_mode=True)

    def forward(self, x):
        # Paddle "SAME" padding of the 2x2 ops: one pixel right and bottom (post-ReLU, so zeros are exact)
        x = F.pad(self.stem1(x), (0, 1, 0, 1))
        branch = self.stem2b(F.pad(self.stem2a(x), (0, 1, 0, 1)))
        x = torch.cat([self.pool(x), branch], dim=1)
        return self.stem4(self.stem3(x))


class HGBlock(nn.Module):
    """num_layers convs in a chain; input ++ every output -> 1x1 -> 1x1 (aggregation)."""

    def __init__(self, cin, mid, cout, num_layers, kernel, residual, light):
        super().__init__()
        conv = HGConvLight if light else HGConv
        self.layers = nn.ModuleList(conv(cin if i == 0 else mid, mid, kernel) for i in range(num_layers))
        total = cin + num_layers * mid
        self.aggregation = nn.Sequential(HGConv(total, cout // 2, 1), HGConv(cout // 2, cout, 1))
        self.residual = residual

    def forward(self, x):
        outs = [x]
        y = x
        for layer in self.layers:
            y = layer(y)
            outs.append(y)
        y = self.aggregation(torch.cat(outs, dim=1))
        return y + x if self.residual else y


class HGStage(nn.Module):
    def __init__(self, cin, mid, cout, num_blocks, num_layers, downsample, light, kernel):
        super().__init__()
        self.downsample = HGConv(cin, cin, 3, stride=2, groups=cin, act=False) if downsample else nn.Identity()
        self.blocks = nn.ModuleList(
            HGBlock(cin if i == 0 else cout, mid, cout, num_layers, kernel, i > 0, light) for i in range(num_blocks)
        )

    def forward(self, x):
        x = self.downsample(x)
        for block in self.blocks:
            x = block(x)
        return x


class HGNetV2Encoder(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.stages = nn.ModuleList(
            HGStage(*args)
            for args in zip(
                cfg["stage_in_channels"],
                cfg["stage_mid_channels"],
                cfg["stage_out_channels"],
                cfg["stage_num_blocks"],
                cfg["stage_num_layers"],
                cfg["stage_downsample"],
                cfg["stage_light_block"],
                cfg["stage_kernel_size"],
            )
        )


class HGNetV2Backbone(nn.Module):
    """Feature map of every stage (strides 4, 8, 16, 32)."""

    def __init__(self, cfg):
        super().__init__()
        if cfg["backbone_act"] != "relu":
            raise NotImplementedError("HGNetV2 is implemented with ReLU only")
        self.embedder = HGEmbeddings(cfg["stem_channels"])
        self.encoder = HGNetV2Encoder(cfg)

    def forward(self, x):
        x = self.embedder(x)
        feats = []
        for stage in self.encoder.stages:
            x = stage(x)
            feats.append(x)
        return feats


class ConvEncoder(nn.Module):
    """Wrapper for the checkpoint's ``model.backbone.model.*`` names."""

    def __init__(self, cfg):
        super().__init__()
        self.model = HGNetV2Backbone(cfg)

    def forward(self, x):
        return self.model(x)


class ConvNormLayer(nn.Module):
    def __init__(self, cin, cout, kernel, stride, padding=None, act=None, eps=1e-5):
        super().__init__()
        padding = (kernel - 1) // 2 if padding is None else padding
        self.conv = nn.Conv2d(cin, cout, kernel, stride, padding, bias=False)
        self.norm = FrozenBatchNorm2d(cout, eps)
        self.activation = _act(act)

    def forward(self, x):
        return self.activation(self.norm(self.conv(x)))


class RepVggBlock(nn.Module):
    """act(conv3x3(x) + conv1x1(x))."""

    def __init__(self, channels, act, eps):
        super().__init__()
        self.conv1 = ConvNormLayer(channels, channels, 3, 1, padding=1, eps=eps)
        self.conv2 = ConvNormLayer(channels, channels, 1, 1, padding=0, eps=eps)
        self.activation = _act(act)

    def forward(self, x):
        return self.activation(self.conv1(x) + self.conv2(x))


class CSPRepLayer(nn.Module):
    """conv3(RepVGG^n(conv1(x)) + conv2(x))."""

    def __init__(self, cin, cout, num_blocks, expansion, act, eps):
        super().__init__()
        hidden = int(cout * expansion)
        self.conv1 = ConvNormLayer(cin, hidden, 1, 1, act=act, eps=eps)
        self.conv2 = ConvNormLayer(cin, hidden, 1, 1, act=act, eps=eps)
        self.bottlenecks = nn.Sequential(*[RepVggBlock(hidden, act, eps) for _ in range(num_blocks)])
        self.conv3 = ConvNormLayer(hidden, cout, 1, 1, act=act, eps=eps) if hidden != cout else nn.Identity()

    def forward(self, x):
        return self.conv3(self.bottlenecks(self.conv1(x)) + self.conv2(x))


class MultiheadAttention(nn.Module):
    """Self-attention; the position embedding goes into queries and keys only."""

    def __init__(self, dim, num_heads):
        super().__init__()
        self.num_heads = num_heads
        self.q_proj = nn.Linear(dim, dim)
        self.k_proj = nn.Linear(dim, dim)
        self.v_proj = nn.Linear(dim, dim)
        self.out_proj = nn.Linear(dim, dim)

    def forward(self, x, pos=None):
        b, n, c = x.shape
        qk = x if pos is None else x + pos

        def heads(t):
            return t.view(b, n, self.num_heads, c // self.num_heads).transpose(1, 2)

        out = F.scaled_dot_product_attention(heads(self.q_proj(qk)), heads(self.k_proj(qk)), heads(self.v_proj(x)))
        return self.out_proj(out.transpose(1, 2).reshape(b, n, c))


class EncoderLayer(nn.Module):
    """Post-norm transformer layer."""

    def __init__(self, dim, num_heads, ffn_dim, act, eps):
        super().__init__()
        self.self_attn = MultiheadAttention(dim, num_heads)
        self.self_attn_layer_norm = nn.LayerNorm(dim, eps=eps)
        self.fc1 = nn.Linear(dim, ffn_dim)
        self.fc2 = nn.Linear(ffn_dim, dim)
        self.activation = _act(act)
        self.final_layer_norm = nn.LayerNorm(dim, eps=eps)

    def forward(self, x, pos):
        x = self.self_attn_layer_norm(x + self.self_attn(x, pos))
        return self.final_layer_norm(x + self.fc2(self.activation(self.fc1(x))))


class AIFI(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.layers = nn.ModuleList(
            EncoderLayer(
                cfg["encoder_hidden_dim"],
                cfg["encoder_attention_heads"],
                cfg["encoder_ffn_dim"],
                cfg["encoder_act"],
                cfg["layer_norm_eps"],
            )
            for _ in range(cfg["encoder_layers"])
        )


def sincos_position_embedding(width, height, dim, temperature, device, dtype):
    """2D sin-cos embedding [1, H*W, dim] (PaddleDetection / HF RT-DETR)."""
    grid_w = torch.arange(width, device=device, dtype=torch.float32)
    grid_h = torch.arange(height, device=device, dtype=torch.float32)
    grid_w, grid_h = torch.meshgrid(grid_w, grid_h, indexing="ij")
    pos_dim = dim // 4
    omega = torch.arange(pos_dim, device=device, dtype=torch.float32) / pos_dim
    omega = 1.0 / (temperature**omega)
    out_w = grid_w.flatten()[:, None] @ omega[None]
    out_h = grid_h.flatten()[:, None] @ omega[None]
    emb = torch.cat([out_w.sin(), out_w.cos(), out_h.sin(), out_h.cos()], dim=1)
    return emb[None].to(dtype)


class HybridEncoder(nn.Module):
    """AIFI on the /32 map, then FPN (top-down) and PAN (bottom-up) of CSP-RepVGG blocks."""

    def __init__(self, cfg):
        super().__init__()
        dim = cfg["encoder_hidden_dim"]
        eps = cfg["batch_norm_eps"]
        act = cfg["csp_act"]
        self.dim = dim
        self.temperature = cfg["positional_encoding_temperature"]
        self.encode_proj_layers = tuple(cfg["encode_proj_layers"])
        n = len(cfg["encoder_in_channels"]) - 1
        self.encoder = nn.ModuleList(AIFI(cfg) for _ in self.encode_proj_layers)

        def csp():
            return CSPRepLayer(dim * 2, dim, 3, cfg["hidden_expansion"], act, eps)

        self.lateral_convs = nn.ModuleList(ConvNormLayer(dim, dim, 1, 1, act=act, eps=eps) for _ in range(n))
        self.fpn_blocks = nn.ModuleList(csp() for _ in range(n))
        self.downsample_convs = nn.ModuleList(ConvNormLayer(dim, dim, 3, 2, act=act, eps=eps) for _ in range(n))
        self.pan_blocks = nn.ModuleList(csp() for _ in range(n))
        self._pos_cache: dict[tuple, torch.Tensor] = {}

    def _pos_embed(self, h, w, ref):
        if torch.compiler.is_compiling():
            return sincos_position_embedding(w, h, self.dim, self.temperature, ref.device, ref.dtype)
        key = (h, w, ref.device, ref.dtype)
        if key not in self._pos_cache:
            self._pos_cache[key] = sincos_position_embedding(w, h, self.dim, self.temperature, ref.device, ref.dtype)
        return self._pos_cache[key]

    def forward(self, feats):
        feats = list(feats)
        for aifi, idx in zip(self.encoder, self.encode_proj_layers):
            b, c, h, w = feats[idx].shape
            x = feats[idx].flatten(2).transpose(1, 2)
            pos = self._pos_embed(h, w, x)
            for layer in aifi.layers:
                x = layer(x, pos)
            feats[idx] = x.transpose(1, 2).reshape(b, c, h, w)

        n = len(self.lateral_convs)
        inner = [feats[-1]]
        for i, (lateral, block) in enumerate(zip(self.lateral_convs, self.fpn_blocks)):
            top = lateral(inner[-1])
            inner[-1] = top
            top = F.interpolate(top, scale_factor=2.0, mode="nearest")
            inner.append(block(torch.cat([top, feats[n - i - 1]], dim=1)))
        inner.reverse()

        outs = [inner[0]]
        for i, (down, block) in enumerate(zip(self.downsample_convs, self.pan_blocks)):
            outs.append(block(torch.cat([down(outs[-1]), inner[i + 1]], dim=1)))
        return outs


def multi_scale_deformable_attention(value, shapes, sampling_locations, attention_weights):
    """value [B, S, nH, hD]; sampling_locations [B, Q, nH, L, P, 2] in [0, 1];
    attention_weights [B, Q, nH, L, P] -> [B, Q, nH * hD]."""
    b, _, n_heads, head_dim = value.shape
    _, q, _, n_levels, n_points, _ = sampling_locations.shape
    values = value.split([h * w for h, w in shapes], dim=1)
    grids = 2 * sampling_locations - 1
    sampled = []
    for lvl, (h, w) in enumerate(shapes):
        v = values[lvl].flatten(2).transpose(1, 2).reshape(b * n_heads, head_dim, h, w)
        g = grids[:, :, :, lvl].transpose(1, 2).flatten(0, 1)
        sampled.append(F.grid_sample(v, g, mode="bilinear", padding_mode="zeros", align_corners=False))
    weights = attention_weights.transpose(1, 2).reshape(b * n_heads, 1, q, n_levels * n_points)
    out = (torch.stack(sampled, dim=-2).flatten(-2) * weights).sum(-1)
    return out.view(b, n_heads * head_dim, q).transpose(1, 2)


class MSDeformableAttention(nn.Module):
    def __init__(self, dim, num_heads, num_levels, num_points):
        super().__init__()
        self.num_heads = num_heads
        self.num_levels = num_levels
        self.num_points = num_points
        self.sampling_offsets = nn.Linear(dim, num_heads * num_levels * num_points * 2)
        self.attention_weights = nn.Linear(dim, num_heads * num_levels * num_points)
        self.value_proj = nn.Linear(dim, dim)
        self.output_proj = nn.Linear(dim, dim)

    def forward(self, query, reference_boxes, memory, shapes):
        """query [B, Q, C]; reference_boxes [B, Q, 4] (cx, cy, w, h) in [0, 1]."""
        b, q, c = query.shape
        nh, nl, npt = self.num_heads, self.num_levels, self.num_points
        value = self.value_proj(memory).view(b, memory.shape[1], nh, c // nh)
        offsets = self.sampling_offsets(query).view(b, q, nh, nl, npt, 2)
        weights = self.attention_weights(query).view(b, q, nh, nl * npt)
        weights = weights.softmax(-1).view(b, q, nh, nl, npt)
        ref = reference_boxes[:, :, None, None, None, :]
        locations = ref[..., :2] + offsets / npt * ref[..., 2:] * 0.5
        out = multi_scale_deformable_attention(value, shapes, locations, weights)
        return self.output_proj(out)


class DecoderLayer(nn.Module):
    def __init__(self, cfg, num_levels):
        super().__init__()
        dim, eps = cfg["d_model"], cfg["layer_norm_eps"]
        heads = cfg["decoder_attention_heads"]
        self.self_attn = MultiheadAttention(dim, heads)
        self.self_attn_layer_norm = nn.LayerNorm(dim, eps=eps)
        self.encoder_attn = MSDeformableAttention(dim, heads, num_levels, cfg["decoder_n_points"])
        self.encoder_attn_layer_norm = nn.LayerNorm(dim, eps=eps)
        self.fc1 = nn.Linear(dim, cfg["decoder_ffn_dim"])
        self.fc2 = nn.Linear(cfg["decoder_ffn_dim"], dim)
        self.activation = _act(cfg["decoder_act"])
        self.final_layer_norm = nn.LayerNorm(dim, eps=eps)

    def forward(self, x, pos, reference_boxes, memory, shapes):
        x = self.self_attn_layer_norm(x + self.self_attn(x, pos))
        attn = self.encoder_attn(x + pos, reference_boxes, memory, shapes)
        x = self.encoder_attn_layer_norm(x + attn)
        return self.final_layer_norm(x + self.fc2(self.activation(self.fc1(x))))


class MLP(nn.Module):
    def __init__(self, cin, hidden, cout, num_layers):
        super().__init__()
        dims = [cin] + [hidden] * (num_layers - 1)
        self.layers = nn.ModuleList(nn.Linear(i, o) for i, o in zip(dims, dims[1:] + [cout]))

    def forward(self, x):
        for i, layer in enumerate(self.layers):
            x = layer(x)
            if i < len(self.layers) - 1:
                x = F.relu(x)
        return x


def inverse_sigmoid(x, eps=1e-5):
    x = x.clamp(0, 1)
    return torch.log(x.clamp(min=eps) / (1 - x).clamp(min=eps))


class Decoder(nn.Module):
    def __init__(self, cfg, num_levels, num_labels):
        super().__init__()
        dim, n = cfg["d_model"], cfg["decoder_layers"]
        self.layers = nn.ModuleList(DecoderLayer(cfg, num_levels) for _ in range(n))
        self.query_pos_head = MLP(4, 2 * dim, dim, 2)
        self.class_embed = nn.ModuleList(nn.Linear(dim, num_labels) for _ in range(n))
        self.bbox_embed = nn.ModuleList(MLP(dim, dim, 4, 3) for _ in range(n))

    def forward(self, target, reference_logits, memory, shapes):
        """Last layer's class logits [B, Q, K] and boxes [B, Q, 4] (cx, cy, w, h)."""
        boxes = reference_logits.sigmoid()
        x = target
        for layer, bbox_head in zip(self.layers, self.bbox_embed):
            pos = self.query_pos_head(boxes)
            x = layer(x, pos, boxes, memory, shapes)
            boxes = torch.sigmoid(bbox_head(x) + inverse_sigmoid(boxes))
        return self.class_embed[-1](x), boxes


class RTDetrModel(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        dim = cfg["d_model"]
        num_labels = len(cfg["labels"])
        num_levels = len(cfg["encoder_in_channels"])
        self.num_queries = cfg["num_queries"]
        self.backbone = ConvEncoder(cfg)
        self.encoder_input_proj = nn.ModuleList(
            nn.Sequential(
                nn.Conv2d(c, cfg["encoder_hidden_dim"], 1, bias=False),
                FrozenBatchNorm2d(cfg["encoder_hidden_dim"], cfg["batch_norm_eps"]),
            )
            for c in cfg["encoder_in_channels"]
        )
        self.encoder = HybridEncoder(cfg)
        self.enc_output = nn.Sequential(nn.Linear(dim, dim), nn.LayerNorm(dim, eps=cfg["layer_norm_eps"]))
        self.enc_score_head = nn.Linear(dim, num_labels)
        self.enc_bbox_head = MLP(dim, dim, 4, 3)
        self.decoder_input_proj = nn.ModuleList(
            nn.Sequential(nn.Conv2d(cfg["encoder_hidden_dim"], dim, 1, bias=False), FrozenBatchNorm2d(dim, cfg["batch_norm_eps"]))
            for _ in range(num_levels)
        )
        self.decoder = Decoder(cfg, num_levels, num_labels)
        self._anchor_cache: dict[tuple, tuple[torch.Tensor, torch.Tensor]] = {}

    @staticmethod
    def _make_anchors(shapes, ref, grid_size, eps):
        anchors = []
        for lvl, (h, w) in enumerate(shapes):
            gy, gx = torch.meshgrid(
                torch.arange(h, dtype=torch.float32, device=ref.device),
                torch.arange(w, dtype=torch.float32, device=ref.device),
                indexing="ij",
            )
            xy = torch.stack([(gx + 0.5) / w, (gy + 0.5) / h], dim=-1)
            wh = torch.full_like(xy, grid_size * 2.0**lvl)
            anchors.append(torch.cat([xy, wh], dim=-1).reshape(1, h * w, 4))
        anchors = torch.cat(anchors, dim=1)
        valid = ((anchors > eps) & (anchors < 1 - eps)).all(-1, keepdim=True)
        logits = torch.log(anchors / (1 - anchors))
        logits = torch.where(valid, logits, torch.full_like(logits, float("inf")))
        return logits.to(ref.dtype), valid

    def _anchors(self, shapes, ref, grid_size=0.05, eps=1e-2):
        """Anchor logits [1, S, 4] (inf where invalid) and validity mask [1, S, 1]."""
        if torch.compiler.is_compiling():
            return self._make_anchors(shapes, ref, grid_size, eps)
        key = (tuple(shapes), ref.device, ref.dtype)
        if key not in self._anchor_cache:
            self._anchor_cache[key] = self._make_anchors(shapes, ref, grid_size, eps)
        return self._anchor_cache[key]

    def forward(self, pixel_values):
        feats = self.backbone(pixel_values)[-len(self.encoder_input_proj) :]
        feats = [proj(f) for proj, f in zip(self.encoder_input_proj, feats)]
        feats = self.encoder(feats)
        sources = [proj(f) for proj, f in zip(self.decoder_input_proj, feats)]
        shapes = [tuple(s.shape[-2:]) for s in sources]
        memory = torch.cat([s.flatten(2).transpose(1, 2) for s in sources], dim=1)

        anchors, valid = self._anchors(shapes, memory)
        output_memory = self.enc_output(valid.to(memory.dtype) * memory)
        enc_logits = self.enc_score_head(output_memory)
        enc_boxes = self.enc_bbox_head(output_memory) + anchors
        topk = enc_logits.max(-1).values.topk(self.num_queries, dim=1).indices
        reference = enc_boxes.gather(1, topk[..., None].expand(-1, -1, 4))
        target = output_memory.gather(1, topk[..., None].expand(-1, -1, output_memory.shape[-1]))
        return self.decoder(target, reference, memory, shapes)


class RTDetr(nn.Module):
    """forward(pixel_values [B, 3, S, S] RGB in [0, 1]) -> [B, Q, K + 4]: class logits ++ cxcywh boxes."""

    def __init__(self, cfg: Mapping[str, Any] | None = None):
        super().__init__()
        self.config = dict(DEFAULT_CONFIG if cfg is None else cfg)
        self.model = RTDetrModel(self.config)

    def forward(self, pixel_values):
        logits, boxes = self.model(pixel_values)
        return torch.cat([logits, boxes], dim=-1)


IGNORED_KEYS = re.compile(r"(\.num_batches_tracked$|^model\.denoising_class_embed\.)")


def checkpoint_names(state: dict) -> dict:
    """Tensor names as this module has them: also takes the transformers 5 / PaddleX names
    (``o_proj``, ``mlp.fc1``, ``encoder.aifi``), and drops the training-only tensors."""
    out = {}
    for k, v in state.items():
        if IGNORED_KEYS.search(k):
            continue
        k = re.sub(r"\.o_proj\.", ".out_proj.", k)
        k = re.sub(r"layers\.(\d+)\.mlp\.fc([12])\.", r"layers.\1.fc\2.", k)
        k = re.sub(r"encoder\.aifi\.(\d+)\.layers", r"encoder.encoder.\1.layers", k)
        out[k] = v
    return out
