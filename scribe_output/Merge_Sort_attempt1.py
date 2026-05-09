def sort_list(lst):
    """Returns a sorted copy of lst using merge sort.
    For all arrays A of integers, let B = sort_list(A). Then for all i, j with
    0 <= i < j < len(B), B[i] <= B[j], and for all k with 0 <= k < len(A), there
    exists l such that 0 <= l < len(B) and B[l] == A[k]."""
    if len(lst) <= 1:
        return list(lst)  # return a copy

    def merge(left, right):
        result = []
        i = 0
        j = 0
        while i < len(left) and j < len(right):
            if left[i] <= right[j]:
                result.append(left[i])
                i += 1
            else:
                result.append(right[j])
                j += 1
        while i < len(left):
            result.append(left[i])
            i += 1
        while j < len(right):
            result.append(right[j])
            j += 1
        return result

    mid = len(lst) // 2
    left_sorted = sort_list(lst[:mid])
    right_sorted = sort_list(lst[mid:])
    return merge(left_sorted, right_sorted)