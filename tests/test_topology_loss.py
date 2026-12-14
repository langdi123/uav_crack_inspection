from __future__ import annotations

import importlib.util
import unittest


@unittest.skipUnless(
    importlib.util.find_spec("torch"),
    "PyTorch is required for topology-loss tests",
)
class TopologyLossTest(unittest.TestCase):
    def test_aligned_boundary_has_lower_loss_than_shifted_boundary(self) -> None:
        import torch

        from src.training.topology_loss import tolerant_boundary_f1_loss

        target = torch.zeros(1, 1, 32, 32)
        target[:, :, 15:17, 4:28] = 1
        aligned = self._logits_from_mask(target)
        shifted_mask = torch.zeros_like(target)
        shifted_mask[:, :, 21:23, 4:28] = 1
        shifted = self._logits_from_mask(shifted_mask)

        aligned_loss = tolerant_boundary_f1_loss(
            aligned,
            target,
            tolerance=2,
        )
        shifted_loss = tolerant_boundary_f1_loss(
            shifted,
            target,
            tolerance=2,
        )

        self.assertLess(float(aligned_loss), 0.01)
        self.assertGreater(
            float(shifted_loss),
            float(aligned_loss) + 0.5,
        )

    def test_spurious_boundary_increases_boundary_loss(self) -> None:
        import torch

        from src.training.topology_loss import tolerant_boundary_f1_loss

        target = torch.zeros(1, 1, 32, 32)
        target[:, :, 15:17, 4:28] = 1
        aligned = self._logits_from_mask(target)
        spurious_mask = target.clone()
        spurious_mask[:, :, 4:10, 4:10] = 1
        spurious = self._logits_from_mask(spurious_mask)

        aligned_loss = tolerant_boundary_f1_loss(
            aligned,
            target,
            tolerance=2,
        )
        spurious_loss = tolerant_boundary_f1_loss(
            spurious,
            target,
            tolerance=2,
        )

        self.assertGreater(
            float(spurious_loss),
            float(aligned_loss) + 0.1,
        )

    def test_fragmented_prediction_has_higher_soft_cldice_loss(self) -> None:
        import torch

        try:
            from src.training.topology_loss import soft_cldice_loss
        except ImportError as exc:
            self.fail(f"topology loss is missing: {exc}")

        target = torch.zeros(1, 1, 32, 32)
        target[:, :, 15:17, 4:28] = 1
        continuous = self._logits_from_mask(target)
        fragmented_mask = target.clone()
        fragmented_mask[:, :, :, 14:19] = 0
        fragmented = self._logits_from_mask(fragmented_mask)

        continuous_loss = soft_cldice_loss(
            continuous,
            target,
            iterations=5,
        )
        fragmented_loss = soft_cldice_loss(
            fragmented,
            target,
            iterations=5,
        )

        self.assertLess(float(continuous_loss), 0.01)
        self.assertGreater(
            float(fragmented_loss),
            float(continuous_loss) + 0.05,
        )

    def test_topology_wrapper_supports_deep_supervision_and_gradients(self) -> None:
        import torch
        from torch import nn

        from src.training.topology_loss import TopologyAwareLoss

        class BaseLoss(nn.Module):
            def forward(self, outputs, targets):
                return outputs[0].square().mean() * 0.01

        logits = torch.randn(1, 2, 32, 32, requires_grad=True)
        target = torch.zeros(1, 1, 32, 32)
        target[:, :, 8:24, 15:17] = 1
        loss_fn = TopologyAwareLoss(
            BaseLoss(),
            topology_weight=0.2,
            iterations=5,
        )

        loss = loss_fn([logits], [target])
        loss.backward()

        self.assertTrue(torch.isfinite(loss))
        self.assertIsNotNone(logits.grad)
        self.assertTrue(torch.isfinite(logits.grad).all())

    def test_boundary_wrapper_has_finite_gradients(self) -> None:
        import torch
        from torch import nn

        from src.training.topology_loss import BoundaryAwareLoss

        class BaseLoss(nn.Module):
            def forward(self, outputs, targets):
                return outputs[0].square().mean() * 0.01

        logits = torch.randn(1, 2, 32, 32, requires_grad=True)
        target = torch.zeros(1, 1, 32, 32)
        target[:, :, 8:24, 15:17] = 1
        loss_fn = BoundaryAwareLoss(
            BaseLoss(),
            boundary_weight=0.1,
            boundary_tolerance=2,
        )

        loss = loss_fn([logits], [target])
        loss.backward()

        self.assertTrue(torch.isfinite(loss))
        self.assertIsNotNone(logits.grad)
        self.assertTrue(torch.isfinite(logits.grad).all())

    def test_topology_boundary_wrapper_has_finite_gradients(self) -> None:
        import torch
        from torch import nn

        from src.training.topology_loss import TopologyBoundaryAwareLoss

        class BaseLoss(nn.Module):
            def forward(self, outputs, targets):
                return outputs[0].square().mean() * 0.01

        logits = torch.randn(1, 2, 32, 32, requires_grad=True)
        target = torch.zeros(1, 1, 32, 32)
        target[:, :, 8:24, 15:17] = 1
        loss_fn = TopologyBoundaryAwareLoss(
            BaseLoss(),
            topology_weight=0.2,
            boundary_weight=0.1,
            iterations=5,
            boundary_tolerance=2,
        )

        loss = loss_fn([logits], [target])
        loss.backward()

        self.assertTrue(torch.isfinite(loss))
        self.assertIsNotNone(logits.grad)
        self.assertTrue(torch.isfinite(logits.grad).all())

    @staticmethod
    def _logits_from_mask(mask):
        import torch

        foreground = torch.where(
            mask > 0,
            torch.tensor(8.0),
            torch.tensor(-8.0),
        )
        return torch.cat([-foreground, foreground], dim=1)


if __name__ == "__main__":
    unittest.main()
