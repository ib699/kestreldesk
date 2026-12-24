# dwm - dynamic window manager
# See LICENSE file for copyright and license details.

include config.mk

SRC = drw.c dwm.c util.c
OBJ = ${SRC:.c=.o}
DIST_DOCS = $(if $(wildcard LICENSE),LICENSE README.md,../LICENSE ../README.md)

all: dwm

.c.o:
	${CC} -c ${CFLAGS} $<

${OBJ}: config.h config.mk
dwm.o: functions.h $(wildcard layouts/*.c themes/*.h)

config.h:
	cp config.def.h $@

dwm: ${OBJ}
	${CC} -o $@ ${OBJ} ${LDFLAGS}

clean:
	rm -f dwm ${OBJ} dwm-${VERSION}.tar.gz config.h

dist: clean
	mkdir -p dwm-${VERSION}
	cp -R Makefile config.def.h config.mk functions.h layouts themes\
		dwm.1 drw.h util.h ${SRC} dwm.png transient.c dwm-${VERSION}
	cp ${DIST_DOCS} dwm-${VERSION}
	tar -cf dwm-${VERSION}.tar dwm-${VERSION}
	gzip dwm-${VERSION}.tar
	rm -rf dwm-${VERSION}

install: all
	mkdir -p ${DESTDIR}${PREFIX}/bin
	cp -f dwm ${DESTDIR}${PREFIX}/bin/kestreldesk
	chmod 755 ${DESTDIR}${PREFIX}/bin/kestreldesk
	mkdir -p ${DESTDIR}${MANPREFIX}/man1
	sed "s/VERSION/${VERSION}/g" < dwm.1 > ${DESTDIR}${MANPREFIX}/man1/kestreldesk.1
	chmod 644 ${DESTDIR}${MANPREFIX}/man1/kestreldesk.1

uninstall:
	rm -f ${DESTDIR}${PREFIX}/bin/kestreldesk\
		${DESTDIR}${MANPREFIX}/man1/kestreldesk.1

.PHONY: all clean dist install uninstall
