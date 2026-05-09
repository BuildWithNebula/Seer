def max_subarray_sum(L):
    """Computes the maximum sum of any contiguous subarray of L using Kadane's algorithm.
    If L is empty, returns 0. Handles negative numbers, zeros, and large values."""
    if not L:
        return 0
    max_current = max_global = L[0]
    for x in L[1:]:
        if max_current + x < x:
            max_current = x
        else:
            max_current += x
        if max_current > max_global:
            max_global = max_current
    return max_global