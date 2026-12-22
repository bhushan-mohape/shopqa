"use strict";
ShopQA.loadSession();
ShopQA.$("#api-base-url").textContent = new URL("api/v1", location.href).href;
