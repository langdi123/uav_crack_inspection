"""Differentiable soft-clDice continuity loss for crack segmentation."""

from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn


def foreground_probability(logits: torch.Tensor) -> torch.Tensor:
    if logits.ndim != 4:
        raise ValueError("foreground_probability expects a BCHW tensor")
    if logits.shape[1] == 1:
        return torch.sigmoid(logits)
    return torch.softmax(logits, dim=1)[:, 1:2]


def soft_erode(image: torch.Tensor) -> torch.Tensor:
    vertical = -F.max_pool2d(
        -image,
        kernel_size=(3, 1),
        stride=1,
        padding=(1, 0),
    )
    horizontal = -F.max_pool2d(
        -image,
        kernel_size=(1, 3),
        stride=1,
        padding=(0, 1),
    )
    return torch.minimum(vertical, horizontal)


def soft_dilate(image: torch.Tensor) -> torch.Tensor:
    return F.max_pool2d(image, kernel_size=3, stride=1, padding=1)


def soft_open(image: torch.Tensor) -> torch.Tensor:
    return soft_dilate(soft_erode(image))


def soft_skeletonize(
    image: torch.Tensor,
    iterations: int = 5,
) -> torch.Tensor:
    if iterations < 1:
        raise ValueError("iterations must be positive")
    opened = soft_open(image)
    skeleton = F.relu(image - opened)
    eroded = image
    for _ in range(iterations):
        eroded = soft_erode(eroded)
        opened = soft_open(eroded)
        delta = F.relu(eroded - opened)
        skeleton = skeleton + F.relu(delta - skeleton * delta)
    return skeleton


def soft_boundary(image: torch.Tensor) -> torch.Tensor:
    """Return a differentiable one-pixel morphological boundary response."""

    return F.relu(soft_dilate(image) - soft_erode(image))


def dilate_with_tolerance(
    image: torch.Tensor,
    tolerance: int,
) -> torch.Tensor:
    if tolerance < 0:
        raise ValueError("tolerance must not be negative")
    if tolerance == 0:
        return image
    kernel_size = 2 * tolerance + 1
    return F.max_pool2d(
        image,
        kernel_size=kernel_size,
        stride=1,
        padding=tolerance,
    )


def tolerant_boundary_f1_loss(
    logits: torch.Tensor,
    target: torch.Tensor,
    tolerance: int = 2,
    epsilon: float = 1e-6,
) -> torch.Tensor:
    """Measure soft boundary agreement within a pixel tolerance."""

    if logits.ndim != 4 or target.ndim != 4:
        raise ValueError("tolerant_boundary_f1_loss expects BCHW tensors")
    probability = foreground_probability(logits)
    if target.shape[1] > 1:
        target = target[:, 1:2]
    target = (target > 0).to(dtype=probability.dtype)
    predicted_boundary = soft_boundary(probability)
    target_boundary = soft_boundary(target)
    tolerated_target = dilate_with_tolerance(target_boundary, tolerance)
    tolerated_prediction = dilate_with_tolerance(
        predicted_boundary,
        tolerance,
    )
    dimensions = (1, 2, 3)
    boundary_precision = (
        (predicted_boundary * tolerated_target).sum(dim=dimensions) + epsilon
    ) / (predicted_boundary.sum(dim=dimensions) + epsilon)
    boundary_recall = (
        (target_boundary * tolerated_prediction).sum(dim=dimensions) + epsilon
    ) / (target_boundary.sum(dim=dimensions) + epsilon)
    boundary_f1 = (
        2.0
        * boundary_precision
        * boundary_recall
        / (boundary_precision + boundary_recall + epsilon)
    )
    return (1.0 - boundary_f1).mean()


def soft_cldice_loss(
    logits: torch.Tensor,
    target: torch.Tensor,
    iterations: int = 5,
    epsilon: float = 1e-6,
) -> torch.Tensor:
    if logits.ndim != 4 or target.ndim != 4:
        raise ValueError("soft_cldice_loss expects BCHW tensors")
    probability = foreground_probability(logits)
    if target.shape[1] > 1:
        target = target[:, 1:2]
    target = (target > 0).to(dtype=probability.dtype)
    predicted_skeleton = soft_skeletonize(
        probability,
        iterations=iterations,
    )
    target_skeleton = soft_skeletonize(target, iterations=iterations)
    dimensions = (1, 2, 3)
    topology_precision = (
        (predicted_skeleton * target).sum(dim=dimensions) + epsilon
    ) / (predicted_skeleton.sum(dim=dimensions) + epsilon)
    topology_sensitivity = (
        (target_skeleton * probability).sum(dim=dimensions) + epsilon
    ) / (target_skeleton.sum(dim=dimensions) + epsilon)
    cldice = (
        2.0
        * topology_precision
        * topology_sensitivity
        / (topology_precision + topology_sensitivity + epsilon)
    )
    return (1.0 - cldice).mean()


class TopologyAwareLoss(nn.Module):
    """Add full-resolution soft-clDice to an existing segmentation loss."""

    def __init__(
        self,
        base_loss: nn.Module,
        topology_weight: float = 0.2,
        iterations: int = 5,
    ) -> None:
        super().__init__()
        if topology_weight < 0:
            raise ValueError("topology_weight must not be negative")
        self.base_loss = base_loss
        self.topology_weight = topology_weight
        self.iterations = iterations

    def forward(self, outputs, targets) -> torch.Tensor:
        base = self.base_loss(outputs, targets)
        full_output = outputs[0] if isinstance(outputs, (list, tuple)) else outputs
        full_target = targets[0] if isinstance(targets, (list, tuple)) else targets
        topology = soft_cldice_loss(
            full_output,
            full_target,
            iterations=self.iterations,
        )
        return base + self.topology_weight * topology


class BoundaryAwareLoss(nn.Module):
    """Add a full-resolution tolerant boundary constraint to a base loss."""

    def __init__(
        self,
        base_loss: nn.Module,
        boundary_weight: float = 0.1,
        boundary_tolerance: int = 2,
    ) -> None:
        super().__init__()
        if boundary_weight < 0:
            raise ValueError("boundary_weight must not be negative")
        if boundary_tolerance < 0:
            raise ValueError("boundary_tolerance must not be negative")
        self.base_loss = base_loss
        self.boundary_weight = boundary_weight
        self.boundary_tolerance = boundary_tolerance

    def forward(self, outputs, targets) -> torch.Tensor:
        base = self.base_loss(outputs, targets)
        full_output = outputs[0] if isinstance(outputs, (list, tuple)) else outputs
        full_target = targets[0] if isinstance(targets, (list, tuple)) else targets
        boundary = tolerant_boundary_f1_loss(
            full_output,
            full_target,
            tolerance=self.boundary_tolerance,
        )
        return base + self.boundary_weight * boundary


class TopologyBoundaryAwareLoss(TopologyAwareLoss):
    """Add full-resolution topology and tolerant boundary constraints."""

    def __init__(
        self,
        base_loss: nn.Module,
        topology_weight: float = 0.2,
        boundary_weight: float = 0.1,
        iterations: int = 5,
        boundary_tolerance: int = 2,
    ) -> None:
        super().__init__(
            base_loss,
            topology_weight=topology_weight,
            iterations=iterations,
        )
        if boundary_weight < 0:
            raise ValueError("boundary_weight must not be negative")
        if boundary_tolerance < 0:
            raise ValueError("boundary_tolerance must not be negative")
        self.boundary_weight = boundary_weight
        self.boundary_tolerance = boundary_tolerance

    def forward(self, outputs, targets) -> torch.Tensor:
        topology_aware = super().forward(outputs, targets)
        full_output = outputs[0] if isinstance(outputs, (list, tuple)) else outputs
        full_target = targets[0] if isinstance(targets, (list, tuple)) else targets
        boundary = tolerant_boundary_f1_loss(
            full_output,
            full_target,
            tolerance=self.boundary_tolerance,
        )
        return topology_aware + self.boundary_weight * boundary
