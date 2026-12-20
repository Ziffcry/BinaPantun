"""Estimate Malay line-end rhymes from spelling."""
import re


def rhyme_parts(lines):
    words = []
    keys = []
    for line in lines:
        match = re.search(r"([a-z]+)[^\w]*$", line.casefold())
        word = match.group(1) if match else ""
        ending = re.search(r"(ai|au|oi|[aeiou])[^aeiou]*$", word)
        words.append(word)
        keys.append(ending.group() if ending else "")
    return words, keys


def has_abab(words, keys):
    return (len(keys) == 4 and all(keys) and keys[0] == keys[2]
            and keys[1] == keys[3] and keys[0] != keys[1]
            and words[0] != words[2] and words[1] != words[3])
