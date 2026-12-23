#!/bin/sh

case $(setxkbmap -query | awk '$1 == "layout:" {print $2}') in
    us) exec setxkbmap -layout ir ;;
    *) exec setxkbmap -layout us ;;
esac
