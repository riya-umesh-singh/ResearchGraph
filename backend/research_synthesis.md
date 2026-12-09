# Research Synthesis

## Sources

### Attention Is All You Need
https://arxiv.org/abs/1706.03762

The authors introduce the Transformer, a new network architecture based solely on attention mechanisms without using recurrence or convolutions. In machine translation tasks, this model achieved superior quality while training significantly faster and being more parallelizable. It established new state-of-the-art translation scores and also generalized successfully to English constituency parsing.

## Questions and answers

**Q: Why is the Transformer faster to train than recurrent models?**

The provided source notes that the Transformer is based solely on attention mechanisms without using recurrence or convolutions, making it more parallelizable and significantly faster to train [1]. However, the source does not contain enough detailed information to fully explain the underlying reasons why it is faster than recurrent models [1].

## Experiments

### Digits classifier experiment
A small neural network that reads handwritten digits (scikit-learn digits dataset), trained on CPU.

| Settings | Status | Test accuracy | Train accuracy |
|---|---|---|---|
| default | success | 0.9583 | 0.9763 |
| learning_rate=1e-05 | success | 0.1778 | 0.1239 |

## Notes and comparisons

### Comparison: learning_rate default -> 1e-05
Settings that changed (before -> after):
- learning_rate: default -> 1e-05

Results (before -> after, difference):
- train_accuracy: 0.9763 -> 0.1239 (difference -0.8524)
- test_accuracy: 0.9583 -> 0.1778 (difference -0.7805)
- train_seconds: 0.28 -> 0.29 (difference 0.01)

Explanation:
The learning rate setting was changed from default to 1e-05. 

Following this change, training accuracy dropped from 0.9763 to 0.1239, test accuracy dropped from 0.9583 to 0.1778, and training time changed from 0.28 to 0.29 seconds. 

A likely explanation, though not proven by these two runs, is that the new learning rate was too small for the network to learn effectively.

## Connections

- Why is the Transformer faster to train than recurrent models? --(question_to_answer)--> Answer: Why is the Transformer faster to train than recurrent models
- Answer: Why is the Transformer faster to train than recurrent models --(derived_from)--> Attention Is All You Need
- Digits classifier experiment --(experiment_to_result)--> Result: test accuracy 0.9583 (default settings)
- Digits classifier experiment --(experiment_to_result)--> Result: test accuracy 0.1778 (learning_rate=1e-05)
- Comparison: learning_rate default -> 1e-05 --(related)--> Digits classifier experiment
- Digits classifier experiment --(derived_from)--> Attention Is All You Need

## References

```bibtex
@misc{ref1,
  title = {Attention Is All You Need},
  eprint = {1706.03762},
  archivePrefix = {arXiv},
  url = {https://arxiv.org/abs/1706.03762}
}
```
