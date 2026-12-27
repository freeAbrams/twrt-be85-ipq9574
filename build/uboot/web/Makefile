# Recovery web page, see be85_web.c
ccflags-y += -I$(srctree)/failsafe -isystem $(srctree)/failsafe/arch -I$(srctree)/failsafe/lwip/include -fno-strict-aliasing

obj-y += be85_web.o be85_dhcp.o pages.o
obj-y += lwip/core/init.o lwip/core/def.o lwip/core/mem.o lwip/core/memp.o lwip/core/pbuf.o lwip/core/netif.o lwip/core/ip.o \
	lwip/core/inet_chksum.o lwip/core/tcp.o lwip/core/tcp_in.o lwip/core/tcp_out.o lwip/core/timeouts.o \
	lwip/core/ipv4/ip4.o lwip/core/ipv4/ip4_addr.o lwip/core/ipv4/etharp.o lwip/core/ipv4/icmp.o lwip/netif/ethernet.o
